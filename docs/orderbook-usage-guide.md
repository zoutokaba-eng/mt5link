# オーダーブック機能 - 使い方ガイド

MT5LINK オーダーブック特殊データの収集・検証・DB投入機能

---

## 📁 ファイル構成

| ファイル | 説明 |
|---------|------|
| `src/orderbook_validator.py` | 検証・正規化ロジック |
| `src/collect_advanced_orderbook.py` | 収集・DB投入スクリプト |
| `src/mt5link_db_writer.py` | DBライター（upsert_orderbook_snapshotメソッド） |
| `sql/add_advanced_data_constraints.sql` | UNIQUE制約追加SQL |

---

## 🚀 クイックスタート

### 1. 単一JSONファイルを処理

```powershell
python src\collect_advanced_orderbook.py --file orderbook_20260219.json
```

### 2. ディレクトリ内のJSONファイルを一括処理

```powershell
python src\collect_advanced_orderbook.py --dir .\orderbook_data\
```

### 3. 標準入力からリアルタイム受信

```powershell
# パイプで接続
mt5_ea_exporter.exe | python src\collect_advanced_orderbook.py --stdin

# または手動入力（テスト用）
python src\collect_advanced_orderbook.py --stdin
# JSON を貼り付けて Enter
# Ctrl+C で終了
```

---

## 📋 入力データ形式

### 必須フィールド

```json
{
  "event_time": "2026-02-19T00:05:00.123Z",
  "symbol": "USDJPY",
  "best_bid_price": 150.125,
  "best_ask_price": 150.128,
  "best_bid_volume": 10.5,
  "best_ask_volume": 9.2,
  "bid_levels": [
    {"price": 150.125, "volume": 10.5},
    {"price": 150.120, "volume": 15.3}
  ],
  "ask_levels": [
    {"price": 150.128, "volume": 9.2},
    {"price": 150.130, "volume": 12.8}
  ]
}
```

### オプションフィールド

```json
{
  "spread_points": 0.003,
  "imbalance_ratio": 0.065
}
```

**注**: 省略した場合は自動計算されます。

---

## 🔍 検証ルール

### 1. フィールド検証

- ✅ **event_time**: ISO8601形式 または Unix timestamp（秒）
- ✅ **symbol**: 空でない文字列（自動で大文字変換）
- ✅ **best_bid_price**: 正の数値
- ✅ **best_ask_price**: 正の数値（bid以上）
- ✅ **best_bid_volume**: 非負の数値
- ✅ **best_ask_volume**: 非負の数値

### 2. レベル配列検証

```json
[
  {"price": 150.125, "volume": 10.5},  // ✅ 価格 > 0, ボリューム >= 0
  {"price": 150.120, "volume": 15.3}
]
```

### 3. 自動計算

**スプレッド**:
```
spread_points = best_ask_price - best_bid_price
```

**インバランス比率**:
```
imbalance_ratio = (best_bid_volume - best_ask_volume) / (best_bid_volume + best_ask_volume)
```
- 範囲: -1.0 ~ 1.0
- 正の値: ビッド優勢
- 負の値: アスク優勢

---

## 💾 データベース格納

### テーブル: `mt5link.mt5_advanced_data`

| カラム | 型 | 説明 |
|--------|----|----|
| symbol | VARCHAR(20) | 通貨ペア |
| data_type | VARCHAR(50) | `"orderbook_snapshot"` |
| event_time | TIMESTAMPTZ | イベント発生時刻 |
| data_json | JSONB | 正規化後のオーダーブックデータ |

### UNIQUE制約

```sql
UNIQUE (symbol, data_type, event_time)
```

同じ (symbol, data_type, event_time) のデータがあれば、`data_json` を更新（UPSERT）。

---

## 📊 データ確認クエリ

### 最新のオーダーブックスナップショット

```sql
SELECT 
    symbol,
    event_time,
    data_json->'best_bid_price' as bid,
    data_json->'best_ask_price' as ask,
    data_json->'imbalance_ratio' as imbalance
FROM mt5link.mt5_advanced_data
WHERE data_type = 'orderbook_snapshot'
ORDER BY event_time DESC
LIMIT 10;
```

### 特定通貨ペアのオーダーブック履歴

```sql
SELECT 
    event_time,
    data_json->'spread_points' as spread,
    data_json->'imbalance_ratio' as imbalance,
    jsonb_array_length(data_json->'bid_levels') as bid_depth,
    jsonb_array_length(data_json->'ask_levels') as ask_depth
FROM mt5link.mt5_advanced_data
WHERE symbol = 'USDJPY' 
  AND data_type = 'orderbook_snapshot'
ORDER BY event_time DESC;
```

### インバランスが高い状況を抽出

```sql
SELECT 
    symbol,
    event_time,
    (data_json->>'imbalance_ratio')::float as imbalance
FROM mt5link.mt5_advanced_data
WHERE data_type = 'orderbook_snapshot'
  AND ABS((data_json->>'imbalance_ratio')::float) > 0.5
ORDER BY event_time DESC;
```

---

## 🐍 Python APIの使い方

### 基本的な使い方

```python
from orderbook_validator import validate_and_normalize_orderbook_payload
from mt5link_db_writer import MT5LinkDBWriter

# 1. EA出力の生JSONデータ
raw_data = {
    "event_time": "2026-02-19T00:05:00.123Z",
    "symbol": "USDJPY",
    "best_bid_price": 150.125,
    "best_ask_price": 150.128,
    "best_bid_volume": 10.5,
    "best_ask_volume": 9.2,
    "bid_levels": [{"price": 150.125, "volume": 10.5}],
    "ask_levels": [{"price": 150.128, "volume": 9.2}],
}

# 2. 検証・正規化
try:
    validated = validate_and_normalize_orderbook_payload(raw_data)
except ValueError as e:
    print(f"検証エラー: {e}")
    exit(1)

# 3. DB投入
writer = MT5LinkDBWriter()
writer.connect()
writer.upsert_orderbook_snapshot(validated)
writer.disconnect()
```

### カスタムデータソース指定

```python
validated = validate_and_normalize_orderbook_payload(
    raw_data,
    source_id="custom_ea_v2",
    data_type="orderbook_snapshot_enhanced"
)
```

---

## 🔄 EA連携例（MT5）

### MQL5でオーダーブックをエクスポート

```mql5
// EA側でオーダーブックをJSON形式で出力
void ExportOrderBook() {
    string json = "{";
    json += "\"event_time\":\"" + TimeToString(TimeCurrent(), TIME_DATE|TIME_SECONDS) + "Z\",";
    json += "\"symbol\":\"" + Symbol() + "\",";
    json += "\"best_bid_price\":" + DoubleToString(SymbolInfoDouble(Symbol(), SYMBOL_BID), _Digits) + ",";
    json += "\"best_ask_price\":" + DoubleToString(SymbolInfoDouble(Symbol(), SYMBOL_ASK), _Digits) + ",";
    // ... (bid_levels, ask_levels を追加)
    json += "}";
    
    // ファイル出力
    int handle = FileOpen("orderbook_export.json", FILE_WRITE|FILE_TXT);
    FileWriteString(handle, json);
    FileClose(handle);
}
```

### Python側で自動収集

```powershell
# 定期的にEAの出力ファイルを監視して処理
python src\collect_advanced_orderbook.py --file "C:\MT5\MQL5\Files\orderbook_export.json"
```

---

## ⚡ パフォーマンス

### UPSERT性能

- **UNIQUE制約による重複回避** - 高速
- **JSONB型** - インデックス検索可能
- **バッチ処理対応** - 複数レコードをまとめて処理

### 推奨設定

```python
# 大量データ処理時はトランザクションをまとめる
writer.conn.autocommit = False
for data in large_dataset:
    writer.upsert_orderbook_snapshot(data)
writer.conn.commit()
```

---

## 🐛 トラブルシューティング

### エラー: `missing required keys`

```
ValueError: missing required keys: ['bid_levels', 'ask_levels']
```

**原因**: 必須フィールドが不足  
**対処**: JSONデータに `bid_levels` と `ask_levels` を追加

---

### エラー: `best_ask_price must be >= best_bid_price`

```
ValueError: best_ask_price must be >= best_bid_price
```

**原因**: Ask価格がBid価格より低い  
**対処**: データの妥当性を確認（クロススプレッドは不正）

---

### エラー: `duplicate key value violates unique constraint`

```
psycopg.errors.UniqueViolation: duplicate key value...
```

**原因**: 同じ (symbol, data_type, event_time) が既に存在  
**対処**: `upsert_orderbook_snapshot()` メソッドを使用（自動でUPDATE）

---

## 📚 関連ドキュメント

- [仕様書](mt5link-phase1-spec-final.md) - システム全体設計
- [運用手順書](mt5link-phase1-runbook.md) - セットアップ手順
- [Athena連携ガイド](athena-mt5-integration-guide.md) - Athena⇔MT5LINK連携

---

**更新日**: 2026-02-19  
**バージョン**: 1.0  
**作成者**: MT5LINK Development Team
