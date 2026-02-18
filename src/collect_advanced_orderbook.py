#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Collect Advanced OrderBook - MT5LINK
====================================
EA出力のオーダーブックJSONを収集・検証・DB投入まで一括処理

使用例:
    # 単一ファイルを処理
    python collect_advanced_orderbook.py --file orderbook_20260218.json
    
    # ディレクトリ内のJSONファイルを一括処理
    python collect_advanced_orderbook.py --dir ./orderbook_data/
    
    # 標準入力からJSON受信（リアルタイム処理）
    echo '{"event_time": "...", "symbol": "USDJPY", ...}' | python collect_advanced_orderbook.py --stdin
"""

import os
import sys
import json
import argparse
import logging
from pathlib import Path
from typing import Optional

# プロジェクト内モジュールのインポート
try:
    from orderbook_validator import validate_and_normalize_orderbook_payload
    from mt5link_db_writer import MT5LinkDBWriter
except ImportError:
    # src/ ディレクトリから実行された場合
    sys.path.insert(0, str(Path(__file__).parent))
    from orderbook_validator import validate_and_normalize_orderbook_payload
    from mt5link_db_writer import MT5LinkDBWriter

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class OrderBookCollector:
    """オーダーブック収集・DB投入クラス"""
    
    def __init__(self):
        """DBライター初期化"""
        self.writer = MT5LinkDBWriter()
        self.success_count = 0
        self.error_count = 0
    
    def connect(self) -> bool:
        """DB接続"""
        return self.writer.connect()
    
    def disconnect(self):
        """DB切断"""
        self.writer.disconnect()
    
    def process_orderbook_json(self, raw_data: dict, source_name: str = "unknown") -> bool:
        """
        オーダーブックJSONを検証してDBに投入
        
        Args:
            raw_data: EA出力の生JSONデータ
            source_name: データソース名（ログ用）
        
        Returns:
            成功時 True、失敗時 False
        """
        try:
            # 1. 検証・正規化
            validated = validate_and_normalize_orderbook_payload(raw_data)
            
            # 2. DB投入
            self.writer.upsert_orderbook_snapshot(validated)
            
            self.success_count += 1
            logger.info(f"✅ [{source_name}] {validated['symbol']} {validated['event_time']}")
            return True
        
        except ValueError as e:
            self.error_count += 1
            logger.error(f"❌ [{source_name}] 検証エラー: {e}")
            return False
        
        except Exception as e:
            self.error_count += 1
            logger.error(f"❌ [{source_name}] DB投入エラー: {e}")
            return False
    
    def process_file(self, file_path: Path) -> int:
        """
        JSONファイルを読み込んで処理
        
        Args:
            file_path: JSONファイルパス
        
        Returns:
            処理成功件数
        """
        # 相対パスの場合は現在のディレクトリを基準に絶対パスに変換
        if not file_path.is_absolute():
            file_path = Path.cwd() / file_path
        
        file_path = file_path.resolve()
        logger.info(f"�� ファイル処理開始: {file_path}")
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # 単一オブジェクトか配列かを判定
            if isinstance(data, list):
                logger.info(f"📦 {len(data)} 件のレコードを検出")
                count = 0
                for i, item in enumerate(data):
                    if self.process_orderbook_json(item, f"{file_path.name}[{i}]"):
                        count += 1
                return count
            else:
                # 単一オブジェクト
                return 1 if self.process_orderbook_json(data, file_path.name) else 0
        
        except json.JSONDecodeError as e:
            logger.error(f"❌ JSONパースエラー [{file_path}]: {e}")
            self.error_count += 1
            return 0
        
        except FileNotFoundError:
            logger.error(f"❌ ファイルが見つかりません: {file_path}")
            self.error_count += 1
            return 0
        
        except Exception as e:
            logger.error(f"❌ ファイル処理エラー [{file_path}]: {e}")
            self.error_count += 1
            return 0
    
    def process_directory(self, dir_path: Path, pattern: str = "*.json") -> int:
        """
        ディレクトリ内のJSONファイルを一括処理
        
        Args:
            dir_path: ディレクトリパス
            pattern: ファイル名パターン（デフォルト: *.json）
        
        Returns:
            処理成功件数
        """
        # 相対パスの場合は現在のディレクトリを基準に絶対パスに変換
        if not dir_path.is_absolute():
            dir_path = Path.cwd() / dir_path
        
        dir_path = dir_path.resolve()
        logger.info(f"📁 ディレクトリ処理開始: {dir_path}")
        
        json_files = list(dir_path.glob(pattern))
        if not json_files:
            logger.warning(f"⚠️ 対象ファイルが見つかりません: {dir_path}/{pattern}")
            return 0
        
        logger.info(f"📦 {len(json_files)} 個のJSONファイルを検出")
        
        total = 0
        for file_path in json_files:
            total += self.process_file(file_path)
        
        return total
    
    def process_stdin(self) -> int:
        """
        標準入力からJSONを読み込んで処理（1行1JSON想定）
        
        Returns:
            処理成功件数
        """
        logger.info("📥 標準入力から読み込み開始（Ctrl+Cで終了）")
        
        count = 0
        line_no = 0
        
        try:
            for line in sys.stdin:
                line_no += 1
                line = line.strip()
                
                if not line:
                    continue
                
                try:
                    data = json.loads(line)
                    if self.process_orderbook_json(data, f"stdin:L{line_no}"):
                        count += 1
                
                except json.JSONDecodeError as e:
                    logger.error(f"❌ JSONパースエラー [stdin:L{line_no}]: {e}")
                    self.error_count += 1
        
        except KeyboardInterrupt:
            logger.info("\n⚠️ ユーザーによる中断")
        
        return count
    
    def show_summary(self):
        """処理結果サマリーを表示"""
        logger.info("\n" + "=" * 60)
        logger.info("📊 処理結果サマリー")
        logger.info("=" * 60)
        logger.info(f"  成功: {self.success_count} 件")
        logger.info(f"  失敗: {self.error_count} 件")
        logger.info(f"  合計: {self.success_count + self.error_count} 件")
        logger.info("=" * 60)


def main():
    """メイン処理"""
    parser = argparse.ArgumentParser(
        description="EA出力オーダーブックJSONを収集・検証・DB投入",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用例:
  # 単一ファイル処理
  %(prog)s --file orderbook_20260218.json
  
  # ディレクトリ一括処理
  %(prog)s --dir ./orderbook_data/
  
  # 標準入力から処理（リアルタイム）
  cat orderbook.json | %(prog)s --stdin
  
  # MT5 EA からパイプで受信
  mt5_ea_output.exe | %(prog)s --stdin
        """
    )
    
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--file', type=Path, help='処理するJSONファイルパス')
    group.add_argument('--dir', type=Path, help='処理するディレクトリパス')
    group.add_argument('--stdin', action='store_true', help='標準入力から読み込み')
    
    parser.add_argument('--pattern', default='*.json', help='ファイル名パターン（--dir使用時）')
    
    args = parser.parse_args()
    
    logger.info("=" * 60)
    logger.info("OrderBook Collector - MT5LINK")
    logger.info("=" * 60)
    
    collector = OrderBookCollector()
    
    # DB接続
    if not collector.connect():
        logger.error("❌ DB接続に失敗しました。環境変数を確認してください。")
        return 1
    
    try:
        # 処理実行
        if args.file:
            collector.process_file(args.file)
        
        elif args.dir:
            collector.process_directory(args.dir, args.pattern)
        
        elif args.stdin:
            collector.process_stdin()
        
        # 結果表示
        collector.show_summary()
    
    finally:
        collector.disconnect()
    
    # 終了コード
    return 0 if collector.error_count == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
