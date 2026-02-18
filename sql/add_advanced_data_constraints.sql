-- ============================================================
-- MT5LINK mt5_advanced_data テーブル制約追加
-- ============================================================
-- オーダーブックの重複を防ぐため、UNIQUE制約を追加
-- 
-- 実行方法:
--   psql -f sql\add_advanced_data_constraints.sql
-- ============================================================

-- UNIQUE制約追加（symbol, data_type, event_time の組み合わせ）
CREATE UNIQUE INDEX IF NOT EXISTS idx_advanced_data_unique 
ON mt5link.mt5_advanced_data(symbol, data_type, event_time);

-- 確認
COMMENT ON INDEX mt5link.idx_advanced_data_unique IS 
'オーダーブックスナップショットの重複防止用UNIQUE制約';

-- テーブル情報表示
\d mt5link.mt5_advanced_data

-- 完了メッセージ
SELECT '✅ mt5_advanced_data にUNIQUE制約を追加しました' AS status;
