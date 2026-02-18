# MT5LINK フェーズ1 仕様書（完成版）

## 1. プロジェクト概要

### 1.1 目的
MetaTrader 5 (MT5) からリアルタイム市場データを取得し、PostgreSQLデータベースに格納するシステムの構築。

### 1.2 スコープ（フェーズ1）
- MT5からのティックデータ、ローソク足データの取得
- PostgreSQLへのデータ永続化
- 基本的なデータ検証と整合性チェック

---

## 2. システムアーキテクチャ

### 2.1 コンポーネント構成
```
MT5 Terminal
    ↓ (MetaTrader5 Python API)
Python Data Collector
    ↓ (psycopg3)
PostgreSQL Database (mt5link schema)
```

### 2.2 技術スタック
- **MT5 API**: MetaTrader5 Python package
- **Database**: PostgreSQL 14+
- **Python**: 3.10+
- **Database Driver**: psycopg[binary] (psycopg3)

---

## 3. データベース設計

### 3.1 スキーマ
- **スキーマ名**: `mt5link`
- **文字コード**: UTF8
- **タイムゾーン**: UTC

### 3.2 テーブル一覧

#### 3.2.1 mt5_market_rates（ローソク足データ）
市場の各時間足データを格納。

| カラム名 | データ型 | 制約 | 説明 |
|---------|---------|-----|-----|
| id | BIGSERIAL | PRIMARY KEY | 自動採番ID |
| symbol | VARCHAR(20) | NOT NULL | 通貨ペア (例: USDJPY) |
| timeframe | VARCHAR(10) | NOT NULL | 時間足 (M1, M5, H1等) |
| candle_time | TIMESTAMPTZ | NOT NULL | 足の開始時刻 |
| open | NUMERIC(18,8) | NOT NULL | 始値 |
| high | NUMERIC(18,8) | NOT NULL | 高値 |
| low | NUMERIC(18,8) | NOT NULL | 安値 |
| close | NUMERIC(18,8) | NOT NULL | 終値 |
| tick_volume | BIGINT | | ティックボリューム |
| spread | INTEGER | | スプレッド |
| real_volume | BIGINT | | 実ボリューム |
| inserted_at | TIMESTAMPTZ | DEFAULT NOW() | 挿入時刻 |

**UNIQUE制約**: (symbol, timeframe, candle_time)

#### 3.2.2 mt5_tick_data（ティックデータ）
価格変動の最小単位データ。

| カラム名 | データ型 | 制約 | 説明 |
|---------|---------|-----|-----|
| id | BIGSERIAL | PRIMARY KEY | 自動採番ID |
| symbol | VARCHAR(20) | NOT NULL | 通貨ペア |
| tick_time | TIMESTAMPTZ | NOT NULL | ティック発生時刻 |
| bid | NUMERIC(18,8) | NOT NULL | ビッド価格 |
| ask | NUMERIC(18,8) | NOT NULL | アスク価格 |
| last | NUMERIC(18,8) | | 約定価格 |
| volume | BIGINT | | ボリューム |
| flags | INTEGER | | フラグ情報 |
| inserted_at | TIMESTAMPTZ | DEFAULT NOW() | 挿入時刻 |

**INDEX**: (symbol, tick_time DESC)

#### 3.2.3 mt5_symbol_info（シンボル情報）
取引可能なシンボルの静的情報。

| カラム名 | データ型 | 制約 | 説明 |
|---------|---------|-----|-----|
| id | SERIAL | PRIMARY KEY | 自動採番ID |
| symbol | VARCHAR(20) | NOT NULL UNIQUE | 通貨ペア |
| description | TEXT | | 説明 |
| digits | INTEGER | | 小数点桁数 |
| contract_size | NUMERIC(18,2) | | 契約サイズ |
| currency_base | VARCHAR(10) | | 基軸通貨 |
| currency_profit | VARCHAR(10) | | 決済通貨 |
| trade_mode | INTEGER | | 取引モード |
| updated_at | TIMESTAMPTZ | DEFAULT NOW() | 更新時刻 |

#### 3.2.4 mt5_account_info（アカウント情報）
MT5アカウントの状態を記録。

| カラム名 | データ型 | 制約 | 説明 |
|---------|---------|-----|-----|
| id | SERIAL | PRIMARY KEY | 自動採番ID |
| account | BIGINT | NOT NULL | アカウント番号 |
| balance | NUMERIC(18,2) | | 残高 |
| equity | NUMERIC(18,2) | | 有効証拠金 |
| margin | NUMERIC(18,2) | | 使用証拠金 |
| margin_free | NUMERIC(18,2) | | 余剰証拠金 |
| margin_level | NUMERIC(10,2) | | 証拠金維持率 |
| snapshot_time | TIMESTAMPTZ | NOT NULL | スナップショット時刻 |
| inserted_at | TIMESTAMPTZ | DEFAULT NOW() | 挿入時刻 |

**INDEX**: (account, snapshot_time DESC)

#### 3.2.5 mt5_positions（ポジション情報）
現在のポジション状態。

| カラム名 | データ型 | 制約 | 説明 |
|---------|---------|-----|-----|
| id | BIGSERIAL | PRIMARY KEY | 自動採番ID |
| ticket | BIGINT | NOT NULL | ポジションチケット |
| symbol | VARCHAR(20) | NOT NULL | 通貨ペア |
| position_type | INTEGER | NOT NULL | ポジションタイプ (0: BUY, 1: SELL) |
| volume | NUMERIC(18,2) | NOT NULL | ロット数 |
| price_open | NUMERIC(18,8) | NOT NULL | 建値 |
| price_current | NUMERIC(18,8) | | 現在価格 |
| sl | NUMERIC(18,8) | | ストップロス |
| tp | NUMERIC(18,8) | | テイクプロフィット |
| profit | NUMERIC(18,2) | | 損益 |
| time_open | TIMESTAMPTZ | NOT NULL | 建玉時刻 |
| snapshot_time | TIMESTAMPTZ | NOT NULL | スナップショット時刻 |
| inserted_at | TIMESTAMPTZ | DEFAULT NOW() | 挿入時刻 |

**UNIQUE制約**: (ticket, snapshot_time)
**INDEX**: (symbol, snapshot_time DESC)

#### 3.2.6 mt5_advanced_data（拡張データ）
その他の市場データやイベント情報。

| カラム名 | データ型 | 制約 | 説明 |
|---------|---------|-----|-----|
| id | BIGSERIAL | PRIMARY KEY | 自動採番ID |
| symbol | VARCHAR(20) | NOT NULL | 通貨ペア |
| data_type | VARCHAR(50) | NOT NULL | データ種別 |
| event_time | TIMESTAMPTZ | NOT NULL | イベント発生時刻 |
| data_json | JSONB | | データ本体 (JSON) |
| inserted_at | TIMESTAMPTZ | DEFAULT NOW() | 挿入時刻 |

**INDEX**: (symbol, data_type, event_time DESC)

---

## 4. データフロー

### 4.1 データ収集フロー
1. Python スクリプトが MT5 API を呼び出し
2. ティックデータまたはローソク足データを取得
3. データ検証（NULL チェック、範囲チェック）
4. psycopg3 経由で PostgreSQL にINSERT
5. エラー時はログ出力とリトライ

### 4.2 エラーハンドリング
- DB接続エラー: 3回まで自動リトライ（指数バックオフ）
- データ不整合: ログ記録後スキップ
- UNIQUE制約違反: ON CONFLICT DO NOTHING で重複回避

---

## 5. セキュリティ

### 5.1 データベース権限
- 専用ユーザー: `mt5link_writer`（書き込み権限のみ）
- 専用ユーザー: `mt5link_reader`（読み取り権限のみ）

### 5.2 接続情報管理
- 環境変数または `.env` ファイルで管理
- リポジトリには含めない

---

## 6. 非機能要件

### 6.1 パフォーマンス
- ティックデータ挿入: 1秒あたり100件以上
- ローソク足データ更新: リアルタイム（遅延1秒以内）

### 6.2 可用性
- データ収集プロセスの自動再起動機能
- ログによる障害検知

### 6.3 保守性
- ログレベル: INFO以上
- ログローテーション: 日次

---

## 7. 今後の拡張（フェーズ2以降）

- Webダッシュボード（Grafana連携）
- アラート機能（価格閾値通知）
- バックテスト用データエクスポート
- マルチアカウント対応

---

**文書バージョン**: 1.0  
**最終更新日**: 2026-02-18  
**作成者**: MT5LINK Development Team
