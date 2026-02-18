# Athena ⇔ MT5LINK データ連携ガイド

## 📋 セットアップ完了

- **データベース**: `athena`（Athenaと共有）
- **MT5LINKスキーマ**: `mt5link`（完全分離）
- **Athenaスキーマ**: `public`（既存、影響なし）

---

## 🔄 主な使用例

### 1. テーブル統計確認

```powershell
python src\athena_mt5_bridge.py
```

### 2. Athena → MT5 ティックデータコピー

```python
# src\athena_mt5_bridge.py の main() 関数で以下をアンコメント:
bridge.sync_athena_ticks_to_mt5(symbol="USD_JPY", limit=100)
```

### 3. MT5 → Athena シグナル生成

```python
# MT5のローソク足データから Athena の delta_signals にシグナル生成
bridge.generate_mt5_signal_to_athena(symbol="USDJPY")
```

### 4. データ比較（クロススキーマJOIN）

```python
# Athena と MT5 のティックデータを比較
bridge.compare_athena_mt5_ticks(
    symbol_athena="USD_JPY", 
    symbol_mt5="USDJPY", 
    minutes=60
)
```

---

## 🛠️ 直接SQLでの連携例

### 例1: MT5データをAthenaフォーマットで参照

```sql
-- MT5のローソク足を Athena の ticks フォーマットに変換
SELECT 
    REPLACE(symbol, 'JPY', '_JPY') as symbol,  -- USDJPY → USD_JPY
    candle_time as timestamp,
    (high + low) / 2 as bid,  -- 簡易Bid
    (high + low) / 2 as ask,  -- 簡易Ask
    'mt5' as source
FROM mt5link.mt5_market_rates
WHERE symbol = 'USDJPY'
ORDER BY candle_time DESC
LIMIT 10;
```

### 例2: Athenaのインテントとしてと連携

```sql
-- MT5のデータに基づいてAthenaのintentsテーブルに挿入
INSERT INTO public.intents (symbol, side, units, timestamp, source, reason)
SELECT 
    REPLACE(symbol, 'JPY', '_JPY'),
    CASE WHEN close > open THEN 'BUY' ELSE 'SELL' END,
    100,
    candle_time,
    'mt5_signal',
    'MT5 candle pattern'
FROM mt5link.mt5_market_rates
WHERE symbol = 'USDJPY'
  AND candle_time > NOW() - INTERVAL '1 hour';
```

### 例3: 両システムのティックを比較分析

```sql
-- Athena vs MT5 のティックデータ統計比較
WITH athena_stats AS (
    SELECT 
        'Athena' as source,
        COUNT(*) as count,
        AVG(bid) as avg_bid,
        MAX(timestamp) as latest
    FROM public.ticks
    WHERE symbol = 'USD_JPY'
      AND timestamp > NOW() - INTERVAL '1 hour'
),
mt5_stats AS (
    SELECT 
        'MT5' as source,
        COUNT(*) as count,
        AVG(bid) as avg_bid,
        MAX(tick_time) as latest
    FROM mt5link.mt5_tick_data
    WHERE symbol = 'USDJPY'
      AND tick_time > NOW() - INTERVAL '1 hour'
)
SELECT * FROM athena_stats
UNION ALL
SELECT * FROM mt5_stats;
```

---

## ⚠️ 重要な注意事項

### 通貨ペア表記の違い

| システム | 形式 | 例 |
|---------|------|-----|
| Athena (OANDA) | アンダースコア区切り | `USD_JPY` |
| MT5 | 連結 | `USDJPY` |

**変換コード例:**
```python
# Athena → MT5
mt5_symbol = athena_symbol.replace('_', '')  # USD_JPY → USDJPY

# MT5 → Athena
athena_symbol = mt5_symbol.replace('JPY', '_JPY')  # USDJPY → USD_JPY
```

### スキーマ指定

```sql
-- ❌ 間違い（publicスキーマと衝突する可能性）
SELECT * FROM ticks;

-- ✅ 正しい（明示的にスキーマ指定）
SELECT * FROM public.ticks;       -- Athena
SELECT * FROM mt5link.mt5_tick_data;  -- MT5
```

---

## 📝 よくある操作

### MT5データをPythonで読み取り

```python
from src.athena_mt5_bridge import AthenaMT5Bridge

bridge = AthenaMT5Bridge()
bridge.connect()

# MT5のローソク足取得
with bridge.conn.cursor() as cur:
    cur.execute("""
        SELECT symbol, candle_time, close
        FROM mt5link.mt5_market_rates
        WHERE symbol = 'USDJPY'
        ORDER BY candle_time DESC
        LIMIT 10
    """)
    rows = cur.fetchall()
    for row in rows:
        print(row)

bridge.disconnect()
```

### Athenaデータを参照

```python
# Athenaの最新ティック取得
with bridge.conn.cursor() as cur:
    cur.execute("""
        SELECT symbol, timestamp, bid, ask
        FROM public.ticks
        WHERE symbol = 'USD_JPY'
        ORDER BY timestamp DESC
        LIMIT 10
    """)
    rows = cur.fetchall()
```

---

## 🔧 トラブルシューティング

### スキーマが見つからない

```sql
-- スキーマ確認
SELECT schema_name FROM information_schema.schemata;

-- テーブル確認
\dt mt5link.*
```

### 権限エラー

```sql
-- 権限確認
\dp mt5link.*

-- 権限付与（postgres ユーザーで実行）
GRANT USAGE ON SCHEMA mt5link TO your_user;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA mt5link TO your_user;
```

---

## 📚 関連ファイル

- [仕様書](mt5link-phase1-spec-final.md) - システム設計詳細
- [運用手順書](mt5link-phase1-runbook.md) - セットアップ手順
- [athena_mt5_bridge.py](../src/athena_mt5_bridge.py) - データブリッジスクリプト

---

**更新日**: 2026-02-19  
**作成者**: MT5LINK Development Team
