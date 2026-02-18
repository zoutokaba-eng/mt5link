#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MT5LINK Database Writer - Phase 1
====================================
MT5からデータを取得してPostgreSQLに書き込むテンプレート

必要パッケージ:
    pip install psycopg[binary] MetaTrader5 python-dotenv

環境変数（.envファイルまたはシステム環境変数）:
    PGHOST, PGPORT, PGUSER, PGPASSWORD, PGDATABASE
"""

import os
import sys
from datetime import datetime, timezone
from typing import Optional
import logging

try:
    import psycopg
    from psycopg import sql
except ImportError:
    print("❌ psycopg が見つかりません。インストールしてください:")
    print("   pip install psycopg[binary]")
    sys.exit(1)

try:
    import MetaTrader5 as mt5
except ImportError:
    print("⚠️ MetaTrader5 が見つかりません。MT5連携が必要な場合はインストールしてください:")
    print("   pip install MetaTrader5")
    mt5 = None

# ロギング設定
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        # logging.FileHandler('logs/mt5link.log', encoding='utf-8')  # 必要に応じて有効化
    ]
)
logger = logging.getLogger(__name__)


class MT5LinkDBWriter:
    """MT5データをPostgreSQLに書き込むクラス"""
    
    def __init__(self):
        """データベース接続情報を環境変数から取得"""
        self.conn_params = {
            'host': os.getenv('PGHOST', '127.0.0.1'),
            'port': os.getenv('PGPORT', '5432'),
            'user': os.getenv('PGUSER', 'mt5link_writer'),
            'password': os.getenv('PGPASSWORD', ''),
            'dbname': os.getenv('PGDATABASE', 'mt5link_db'),
        }
        self.conn: Optional[psycopg.Connection] = None
    
    def connect(self) -> bool:
        """データベースに接続"""
        try:
            self.conn = psycopg.connect(**self.conn_params)
            logger.info(f"✅ PostgreSQLに接続しました: {self.conn_params['dbname']}")
            return True
        except psycopg.OperationalError as e:
            logger.error(f"❌ DB接続エラー: {e}")
            return False
    
    def disconnect(self):
        """データベース接続を切断"""
        if self.conn:
            self.conn.close()
            logger.info("📤 PostgreSQL接続を切断しました")
    
    def insert_market_rate(self, symbol: str, timeframe: str, candle_time: datetime,
                          open_price: float, high: float, low: float, close: float,
                          tick_volume: int = None, spread: int = None, real_volume: int = None):
        """ローソク足データを挿入
        
        Args:
            symbol: 通貨ペア（例: "USDJPY"）
            timeframe: 時間足（例: "M5", "H1"）
            candle_time: ローソク足の開始時刻（UTC推奨）
            open_price: 始値
            high: 高値
            low: 安値
            close: 終値
            tick_volume: ティックボリューム（オプション）
            spread: スプレッド（オプション）
            real_volume: 実ボリューム（オプション）
        """
        query = sql.SQL("""
            INSERT INTO mt5link.mt5_market_rates 
            (symbol, timeframe, candle_time, open, high, low, close, tick_volume, spread, real_volume)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (symbol, timeframe, candle_time) DO NOTHING
        """)
        
        try:
            with self.conn.cursor() as cur:
                cur.execute(query, (
                    symbol, timeframe, candle_time, open_price, high, low, close,
                    tick_volume, spread, real_volume
                ))
                self.conn.commit()
                logger.info(f"✅ ローソク足データ挿入: {symbol} {timeframe} {candle_time}")
        except Exception as e:
            self.conn.rollback()
            logger.error(f"❌ ローソク足挿入エラー: {e}")
    
    def insert_tick_data(self, symbol: str, tick_time: datetime, 
                        bid: float, ask: float, 
                        last: float = None, volume: int = None, flags: int = None):
        """ティックデータを挿入
        
        Args:
            symbol: 通貨ペア
            tick_time: ティック時刻（UTC推奨）
            bid: ビッド価格
            ask: アスク価格
            last: 約定価格（オプション）
            volume: ボリューム（オプション）
            flags: フラグ情報（オプション）
        """
        query = sql.SQL("""
            INSERT INTO mt5link.mt5_tick_data 
            (symbol, tick_time, bid, ask, last, volume, flags)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """)
        
        try:
            with self.conn.cursor() as cur:
                cur.execute(query, (symbol, tick_time, bid, ask, last, volume, flags))
                self.conn.commit()
                logger.debug(f"✅ ティックデータ挿入: {symbol} {tick_time}")
        except Exception as e:
            self.conn.rollback()
            logger.error(f"❌ ティック挿入エラー: {e}")
    
    def insert_advanced_data(self, symbol: str, data_type: str, 
                            event_time: datetime, data_json: dict):
        """拡張データを挿入（JSONB形式）
        
        Args:
            symbol: 通貨ペア
            data_type: データ種別（例: "spread_widening", "news_event"）
            event_time: イベント発生時刻
            data_json: JSONデータ本体（dict型）
        """
        query = sql.SQL("""
            INSERT INTO mt5link.mt5_advanced_data 
            (symbol, data_type, event_time, data_json)
            VALUES (%s, %s, %s, %s)
        """)
        
        try:
            with self.conn.cursor() as cur:
                cur.execute(query, (symbol, data_type, event_time, psycopg.types.json.Jsonb(data_json)))
                self.conn.commit()
                logger.info(f"✅ 拡張データ挿入: {symbol} {data_type} {event_time}")
        except Exception as e:
            self.conn.rollback()
            logger.error(f"❌ 拡張データ挿入エラー: {e}")
    
    def upsert_orderbook_snapshot(self, validated_data: dict):
        """オーダーブックスナップショットを挿入（重複時は更新）
        
        Args:
            validated_data: validate_and_normalize_orderbook_payload() の戻り値
                {
                    "event_time": datetime(UTC),
                    "symbol": "USDJPY",
                    "data_type": "orderbook_snapshot",
                    "source_id": "ea_orderbook_exporter",
                    "payload_json": {...},
                }
        
        Note:
            同じ (symbol, data_type, event_time) の組み合わせが既に存在する場合は
            data_json を更新します（ON CONFLICT DO UPDATE）
        """
        query = sql.SQL("""
            INSERT INTO mt5link.mt5_advanced_data 
            (symbol, data_type, event_time, data_json)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (symbol, data_type, event_time) 
            DO UPDATE SET 
                data_json = EXCLUDED.data_json,
                inserted_at = NOW()
        """)
        
        try:
            symbol = validated_data["symbol"]
            data_type = validated_data.get("data_type", "orderbook_snapshot")
            event_time = validated_data["event_time"]
            payload_json = validated_data["payload_json"]
            
            # source_id を payload に追加
            source_id = validated_data.get("source_id")
            if source_id:
                payload_json = {**payload_json, "source_id": source_id}
            
            with self.conn.cursor() as cur:
                cur.execute(query, (
                    symbol,
                    data_type,
                    event_time,
                    psycopg.types.json.Jsonb(payload_json)
                ))
                self.conn.commit()
                logger.info(f"✅ オーダーブック挿入: {symbol} {event_time}")
        except Exception as e:
            self.conn.rollback()
            logger.error(f"❌ オーダーブック挿入エラー: {e}")
            raise
    
    def fetch_latest_rates(self, symbol: str, limit: int = 10):
        """最新のローソク足データを取得（動作確認用）
        
        Args:
            symbol: 通貨ペア
            limit: 取得件数
        
        Returns:
            list: レコードのリスト
        """
        query = sql.SQL("""
            SELECT symbol, timeframe, candle_time, open, high, low, close
            FROM mt5link.mt5_market_rates
            WHERE symbol = %s
            ORDER BY candle_time DESC
            LIMIT %s
        """)
        
        try:
            with self.conn.cursor() as cur:
                cur.execute(query, (symbol, limit))
                rows = cur.fetchall()
                return rows
        except Exception as e:
            logger.error(f"❌ データ取得エラー: {e}")
            return []


def test_database_connection():
    """データベース接続テスト"""
    logger.info("=" * 60)
    logger.info("MT5LINK データベース接続テスト")
    logger.info("=" * 60)
    
    writer = MT5LinkDBWriter()
    
    # 接続テスト
    if not writer.connect():
        logger.error("接続に失敗しました。環境変数を確認してください。")
        return False
    
    # サンプルデータ挿入テスト
    logger.info("\n📝 サンプルデータ挿入テスト...")
    test_time = datetime.now(timezone.utc)
    
    writer.insert_market_rate(
        symbol="USDJPY",
        timeframe="M5",
        candle_time=test_time,
        open_price=149.500,
        high=149.550,
        low=149.480,
        close=149.520,
        tick_volume=1250
    )
    
    # 拡張データ挿入テスト
    writer.insert_advanced_data(
        symbol="USDJPY",
        data_type="test_event",
        event_time=test_time,
        data_json={"source": "test", "value": 123.45}
    )
    
    # データ取得テスト
    logger.info("\n📊 データ取得テスト...")
    rows = writer.fetch_latest_rates("USDJPY", limit=5)
    if rows:
        logger.info(f"取得件数: {len(rows)}")
        for row in rows:
            logger.info(f"  {row}")
    else:
        logger.warning("データが取得できませんでした")
    
    writer.disconnect()
    logger.info("\n✅ テスト完了")
    return True


def main_mt5_data_collector():
    """MT5からデータを収集してDBに書き込むメインループ（サンプル）"""
    if mt5 is None:
        logger.error("MetaTrader5パッケージがインストールされていません")
        return
    
    # MT5初期化
    if not mt5.initialize():
        logger.error("MT5の初期化に失敗しました")
        return
    
    logger.info(f"MT5バージョン: {mt5.version()}")
    
    writer = MT5LinkDBWriter()
    if not writer.connect():
        mt5.shutdown()
        return
    
    try:
        # 例: USDJPYの最新ティックを取得
        symbol = "USDJPY"
        tick = mt5.symbol_info_tick(symbol)
        
        if tick:
            writer.insert_tick_data(
                symbol=symbol,
                tick_time=datetime.fromtimestamp(tick.time, tz=timezone.utc),
                bid=tick.bid,
                ask=tick.ask,
                last=tick.last,
                volume=tick.volume
            )
        
        # 例: H1のローソク足を取得
        rates = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_H1, 0, 10)
        if rates is not None:
            for rate in rates:
                writer.insert_market_rate(
                    symbol=symbol,
                    timeframe="H1",
                    candle_time=datetime.fromtimestamp(rate['time'], tz=timezone.utc),
                    open_price=rate['open'],
                    high=rate['high'],
                    low=rate['low'],
                    close=rate['close'],
                    tick_volume=rate['tick_volume'],
                    real_volume=rate['real_volume']
                )
        
        logger.info("✅ データ収集完了")
    
    except Exception as e:
        logger.error(f"❌ データ収集エラー: {e}")
    
    finally:
        writer.disconnect()
        mt5.shutdown()


if __name__ == "__main__":
    # 接続テストのみ実行（MT5不要）
    test_database_connection()
    
    # MT5連携が必要な場合は以下のコメントを外す
    # main_mt5_data_collector()
