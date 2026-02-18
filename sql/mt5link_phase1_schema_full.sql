-- ============================================================
-- MT5LINK Phase1 Database Schema - Full Version
-- ============================================================
-- PostgreSQL 14+
-- Encoding: UTF8
-- Timezone: UTC
-- ============================================================

-- スキーマ作成
CREATE SCHEMA IF NOT EXISTS mt5link;

-- ============================================================
-- 1. mt5_market_rates (ローソク足データ)
-- ============================================================
CREATE TABLE IF NOT EXISTS mt5link.mt5_market_rates (
    id BIGSERIAL PRIMARY KEY,
    symbol VARCHAR(20) NOT NULL,
    timeframe VARCHAR(10) NOT NULL,
    candle_time TIMESTAMPTZ NOT NULL,
    open NUMERIC(18,8) NOT NULL,
    high NUMERIC(18,8) NOT NULL,
    low NUMERIC(18,8) NOT NULL,
    close NUMERIC(18,8) NOT NULL,
    tick_volume BIGINT,
    spread INTEGER,
    real_volume BIGINT,
    inserted_at TIMESTAMPTZ DEFAULT NOW() NOT NULL
);

-- UNIQUE制約（重複防止）
CREATE UNIQUE INDEX IF NOT EXISTS idx_market_rates_unique 
ON mt5link.mt5_market_rates(symbol, timeframe, candle_time);

-- 検索最適化用INDEX
CREATE INDEX IF NOT EXISTS idx_market_rates_symbol_time 
ON mt5link.mt5_market_rates(symbol, candle_time DESC);

COMMENT ON TABLE mt5link.mt5_market_rates IS 'MT5ローソク足データ（OHLC）';

-- ============================================================
-- 2. mt5_tick_data (ティックデータ)
-- ============================================================
CREATE TABLE IF NOT EXISTS mt5link.mt5_tick_data (
    id BIGSERIAL PRIMARY KEY,
    symbol VARCHAR(20) NOT NULL,
    tick_time TIMESTAMPTZ NOT NULL,
    bid NUMERIC(18,8) NOT NULL,
    ask NUMERIC(18,8) NOT NULL,
    last NUMERIC(18,8),
    volume BIGINT,
    flags INTEGER,
    inserted_at TIMESTAMPTZ DEFAULT NOW() NOT NULL
);

-- 高速検索用INDEX
CREATE INDEX IF NOT EXISTS idx_tick_data_symbol_time 
ON mt5link.mt5_tick_data(symbol, tick_time DESC);

-- 時刻ベース検索最適化
CREATE INDEX IF NOT EXISTS idx_tick_data_time 
ON mt5link.mt5_tick_data(tick_time DESC);

COMMENT ON TABLE mt5link.mt5_tick_data IS 'MT5ティックデータ（価格変動最小単位）';

-- ============================================================
-- 3. mt5_symbol_info (シンボル情報)
-- ============================================================
CREATE TABLE IF NOT EXISTS mt5link.mt5_symbol_info (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(20) NOT NULL UNIQUE,
    description TEXT,
    digits INTEGER,
    contract_size NUMERIC(18,2),
    currency_base VARCHAR(10),
    currency_profit VARCHAR(10),
    currency_margin VARCHAR(10),
    trade_mode INTEGER,
    min_lot NUMERIC(10,2),
    max_lot NUMERIC(10,2),
    lot_step NUMERIC(10,2),
    updated_at TIMESTAMPTZ DEFAULT NOW() NOT NULL
);

COMMENT ON TABLE mt5link.mt5_symbol_info IS 'MT5シンボル（通貨ペア等）の静的情報';

-- ============================================================
-- 4. mt5_account_info (アカウント情報)
-- ============================================================
CREATE TABLE IF NOT EXISTS mt5link.mt5_account_info (
    id SERIAL PRIMARY KEY,
    account BIGINT NOT NULL,
    balance NUMERIC(18,2),
    equity NUMERIC(18,2),
    margin NUMERIC(18,2),
    margin_free NUMERIC(18,2),
    margin_level NUMERIC(10,2),
    profit NUMERIC(18,2),
    snapshot_time TIMESTAMPTZ NOT NULL,
    inserted_at TIMESTAMPTZ DEFAULT NOW() NOT NULL
);

-- アカウント別時系列検索
CREATE INDEX IF NOT EXISTS idx_account_info_snapshot 
ON mt5link.mt5_account_info(account, snapshot_time DESC);

COMMENT ON TABLE mt5link.mt5_account_info IS 'MT5アカウント残高・証拠金情報のスナップショット';

-- ============================================================
-- 5. mt5_positions (ポジション情報)
-- ============================================================
CREATE TABLE IF NOT EXISTS mt5link.mt5_positions (
    id BIGSERIAL PRIMARY KEY,
    ticket BIGINT NOT NULL,
    symbol VARCHAR(20) NOT NULL,
    position_type INTEGER NOT NULL,
    volume NUMERIC(18,2) NOT NULL,
    price_open NUMERIC(18,8) NOT NULL,
    price_current NUMERIC(18,8),
    sl NUMERIC(18,8),
    tp NUMERIC(18,8),
    profit NUMERIC(18,2),
    swap NUMERIC(18,2),
    commission NUMERIC(18,2),
    time_open TIMESTAMPTZ NOT NULL,
    snapshot_time TIMESTAMPTZ NOT NULL,
    inserted_at TIMESTAMPTZ DEFAULT NOW() NOT NULL
);

-- UNIQUE制約（同一チケットの同時刻スナップショット防止）
CREATE UNIQUE INDEX IF NOT EXISTS idx_positions_unique 
ON mt5link.mt5_positions(ticket, snapshot_time);

-- シンボル別検索最適化
CREATE INDEX IF NOT EXISTS idx_positions_symbol_time 
ON mt5link.mt5_positions(symbol, snapshot_time DESC);

COMMENT ON TABLE mt5link.mt5_positions IS 'MT5保有ポジション情報のスナップショット';

-- ============================================================
-- 6. mt5_advanced_data (拡張データ)
-- ============================================================
CREATE TABLE IF NOT EXISTS mt5link.mt5_advanced_data (
    id BIGSERIAL PRIMARY KEY,
    symbol VARCHAR(20) NOT NULL,
    data_type VARCHAR(50) NOT NULL,
    event_time TIMESTAMPTZ NOT NULL,
    data_json JSONB,
    inserted_at TIMESTAMPTZ DEFAULT NOW() NOT NULL
);

-- 複合INDEX（データ種別とシンボル別検索最適化）
CREATE INDEX IF NOT EXISTS idx_advanced_data_type_symbol 
ON mt5link.mt5_advanced_data(symbol, data_type, event_time DESC);

-- JSONB用GINインデックス（JSON内検索高速化）
CREATE INDEX IF NOT EXISTS idx_advanced_data_json 
ON mt5link.mt5_advanced_data USING GIN(data_json);

COMMENT ON TABLE mt5link.mt5_advanced_data IS 'MT5その他拡張データ（イベント、カスタムインジケータ等）';

-- ============================================================
-- 権限設定
-- ============================================================

-- 書き込み専用ユーザー（mt5link_writer）
-- ※事前に CREATE USER mt5link_writer WITH PASSWORD 'your_password'; を実行
GRANT USAGE ON SCHEMA mt5link TO mt5link_writer;
GRANT INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA mt5link TO mt5link_writer;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA mt5link TO mt5link_writer;

-- 読み取り専用ユーザー（mt5link_reader）
-- ※事前に CREATE USER mt5link_reader WITH PASSWORD 'your_password'; を実行
GRANT USAGE ON SCHEMA mt5link TO mt5link_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA mt5link TO mt5link_reader;

-- ============================================================
-- 動作確認クエリ
-- ============================================================

-- テーブル一覧確認
-- \dt mt5link.*

-- サンプルデータ挿入確認（任意）
/*
INSERT INTO mt5link.mt5_market_rates (symbol, timeframe, candle_time, open, high, low, close, tick_volume)
VALUES ('USDJPY', 'M5', '2026-02-18 09:00:00+00', 149.50, 149.55, 149.48, 149.52, 1200)
ON CONFLICT (symbol, timeframe, candle_time) DO NOTHING;

SELECT * FROM mt5link.mt5_market_rates ORDER BY candle_time DESC LIMIT 5;
*/

-- ============================================================
-- End of Schema
-- ============================================================
