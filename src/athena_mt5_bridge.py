#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Athena ⇔ MT5LINK データブリッジ
====================================
AthenaのpublicスキーマとMT5LINKのmt5linkスキーマ間でデータを連携

使用例：
1. MT5のローソク足データをAthenaのintentsに反映
2. Athenaのtickデータと、MT5のtickデータを比較
3. クロススキーマでのJOIN分析
"""

import os
import sys
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Optional
import logging

try:
    import psycopg
    from psycopg import sql
except ImportError:
    print("❌ psycopg が見つかりません: pip install psycopg[binary]")
    sys.exit(1)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class AthenaMT5Bridge:
    """Athena と MT5LINK のデータブリッジ"""
    
    def __init__(self):
        """データベース接続（同じDB、異なるスキーマ）"""
        self.conn_params = {
            'host': os.getenv('PGHOST', '127.0.0.1'),
            'port': os.getenv('PGPORT', '5432'),
            'user': os.getenv('PGUSER', 'postgres'),
            'password': os.getenv('PGPASSWORD', ''),
            'dbname': os.getenv('PGDATABASE', 'athena'),  # 同じDB
        }
        self.conn: Optional[psycopg.Connection] = None
    
    def connect(self) -> bool:
        """データベースに接続"""
        try:
            self.conn = psycopg.connect(**self.conn_params)
            logger.info(f"✅ DB接続: {self.conn_params['dbname']}")
            return True
        except Exception as e:
            logger.error(f"❌ DB接続エラー: {e}")
            return False
    
    def disconnect(self):
        """接続切断"""
        if self.conn:
            self.conn.close()
            logger.info("📤 DB接続を切断")
    
    # ============================================================
    # 1. Athena → MT5LINK へのデータコピー
    # ============================================================
    
    def sync_athena_ticks_to_mt5(self, symbol: str = "USD_JPY", limit: int = 100):
        """Athena の ticks を MT5LINK の mt5_tick_data にコピー
        
        Args:
            symbol: 通貨ペア（Athena形式: USD_JPY）
            limit: コピー件数
        """
        query = sql.SQL("""
            INSERT INTO mt5link.mt5_tick_data (symbol, tick_time, bid, ask, inserted_at)
            SELECT 
                REPLACE({symbol}, '_', '') as symbol,  -- USD_JPY → USDJPY
                timestamp as tick_time,
                bid,
                ask,
                NOW() as inserted_at
            FROM public.ticks
            WHERE symbol = {symbol}
            ORDER BY timestamp DESC
            LIMIT {limit}
            ON CONFLICT DO NOTHING
        """).format(
            symbol=sql.Literal(symbol),
            limit=sql.Literal(limit)
        )
        
        try:
            with self.conn.cursor() as cur:
                cur.execute(query)
                self.conn.commit()
                logger.info(f"✅ Athena → MT5LINK: {cur.rowcount} 件のティックをコピー")
                return cur.rowcount
        except Exception as e:
            self.conn.rollback()
            logger.error(f"❌ データコピーエラー: {e}")
            return 0
    
    # ============================================================
    # 2. MT5LINK → Athena へのシグナル生成
    # ============================================================
    
    def generate_mt5_signal_to_athena(self, symbol: str = "USDJPY"):
        """MT5のローソク足データを分析して Athena の delta_signals にシグナル生成
        
        Args:
            symbol: 通貨ペア（MT5形式: USDJPY）
        """
        # MT5の直近5本のM5ローソク足を取得
        query_mt5 = sql.SQL("""
            SELECT candle_time, open, high, low, close
            FROM mt5link.mt5_market_rates
            WHERE symbol = {symbol} AND timeframe = 'M5'
            ORDER BY candle_time DESC
            LIMIT 5
        """).format(symbol=sql.Literal(symbol))
        
        try:
            with self.conn.cursor() as cur:
                cur.execute(query_mt5)
                rows = cur.fetchall()
                
                if len(rows) < 2:
                    logger.warning("データ不足: MT5ローソク足が2本未満")
                    return
                
                # 簡易シグナル生成（サンプル: 上昇トレンド検出）
                latest_close = float(rows[0][4])
                prev_close = float(rows[1][4])
                
                if latest_close > prev_close:
                    side = "BUY"
                    score = (latest_close - prev_close) / prev_close * 100
                else:
                    side = "SELL"
                    score = (prev_close - latest_close) / prev_close * 100
                
                # Athena の delta_signals に挿入（テーブルがある場合）
                insert_query = sql.SQL("""
                    INSERT INTO public.delta_signals (symbol, side, score, timestamp, source)
                    VALUES ({symbol}, {side}, {score}, NOW(), 'mt5_bridge')
                """).format(
                    symbol=sql.Literal(symbol.replace('JPY', '_JPY')),  # USDJPY → USD_JPY
                    side=sql.Literal(side),
                    score=sql.Literal(score)
                )
                
                cur.execute(insert_query)
                self.conn.commit()
                logger.info(f"✅ MT5シグナル生成: {symbol} {side} スコア={score:.4f}")
        
        except Exception as e:
            self.conn.rollback()
            logger.error(f"❌ シグナル生成エラー: {e}")
    
    # ============================================================
    # 3. クロススキーマ分析（JOIN）
    # ============================================================
    
    def compare_athena_mt5_ticks(self, symbol_athena: str = "USD_JPY", 
                                  symbol_mt5: str = "USDJPY", minutes: int = 5):
        """Athena と MT5 のティックデータを比較
        
        Args:
            symbol_athena: Athena通貨ペア形式
            symbol_mt5: MT5通貨ペア形式
            minutes: 比較する直近N分
        """
        query = sql.SQL("""
            SELECT 
                'Athena' as source,
                COUNT(*) as tick_count,
                AVG(bid) as avg_bid,
                AVG(ask) as avg_ask
            FROM public.ticks
            WHERE symbol = {symbol_athena}
              AND timestamp > NOW() - INTERVAL '{minutes} minutes'
            
            UNION ALL
            
            SELECT 
                'MT5' as source,
                COUNT(*) as tick_count,
                AVG(bid) as avg_bid,
                AVG(ask) as avg_ask
            FROM mt5link.mt5_tick_data
            WHERE symbol = {symbol_mt5}
              AND tick_time > NOW() - INTERVAL '{minutes} minutes'
        """).format(
            symbol_athena=sql.Literal(symbol_athena),
            symbol_mt5=sql.Literal(symbol_mt5),
            minutes=sql.Literal(minutes)
        )
        
        try:
            with self.conn.cursor() as cur:
                cur.execute(query)
                rows = cur.fetchall()
                
                logger.info(f"\n📊 Athena vs MT5 比較（直近{minutes}分）:")
                for row in rows:
                    source, count, avg_bid, avg_ask = row
                    logger.info(f"  {source:8} | ティック数: {count:5} | "
                              f"平均Bid: {avg_bid:.5f} | 平均Ask: {avg_ask:.5f}")
                
                return rows
        except Exception as e:
            logger.error(f"❌ 比較エラー: {e}")
            return []
    
    # ============================================================
    # 4. テーブル統計情報
    # ============================================================
    
    def show_table_stats(self):
        """各スキーマのテーブル統計を表示"""
        query = sql.SQL("""
            SELECT 
                schemaname,
                tablename,
                pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) AS size
            FROM pg_tables
            WHERE schemaname IN ('public', 'mt5link')
            ORDER BY schemaname, tablename
        """)
        
        try:
            with self.conn.cursor() as cur:
                cur.execute(query)
                rows = cur.fetchall()
                
                current_schema = None
                logger.info("\n📊 テーブル統計:")
                for schema, table, size in rows:
                    if schema != current_schema:
                        logger.info(f"\n  [{schema} スキーマ]")
                        current_schema = schema
                    logger.info(f"    {table:30} | サイズ: {size}")
        except Exception as e:
            logger.error(f"❌ 統計取得エラー: {e}")


def main():
    """メイン処理"""
    logger.info("=" * 60)
    logger.info("Athena ⇔ MT5LINK データブリッジ")
    logger.info("=" * 60)
    
    bridge = AthenaMT5Bridge()
    
    if not bridge.connect():
        return
    
    try:
        # 1. テーブル統計表示
        bridge.show_table_stats()
        
        # 2. Athena → MT5 ティックコピー（テーブルがある場合）
        # bridge.sync_athena_ticks_to_mt5(symbol="USD_JPY", limit=10)
        
        # 3. MT5 → Athena シグナル生成（delta_signalsテーブルがある場合）
        # bridge.generate_mt5_signal_to_athena(symbol="USDJPY")
        
        # 4. データ比較
        # bridge.compare_athena_mt5_ticks(symbol_athena="USD_JPY", symbol_mt5="USDJPY", minutes=60)
        
        logger.info("\n✅ ブリッジ処理完了")
    
    except Exception as e:
        logger.error(f"❌ エラー: {e}")
    
    finally:
        bridge.disconnect()


if __name__ == "__main__":
    main()
