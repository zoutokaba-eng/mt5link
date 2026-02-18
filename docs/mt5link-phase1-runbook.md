# MT5LINK フェーズ1 運用手順書（Runbook）

## 目次
1. [事前準備](#1-事前準備)
2. [環境構築](#2-環境構築)
3. [データベースセットアップ](#3-データベースセットアップ)
4. [アプリケーションデプロイ](#4-アプリケーションデプロイ)
5. [動作確認](#5-動作確認)
6. [日次運用](#6-日次運用)
7. [トラブルシューティング](#7-トラブルシューティング)

---

## 1. 事前準備

### 1.1 必要なソフトウェア
- **MetaTrader 5**: Windows版インストール済み
- **PostgreSQL**: 14以上
- **Python**: 3.10以上
- **Git**: バージョン管理用（オプション）

### 1.2 アカウント情報の確認
- MT5 デモまたはライブアカウント
- PostgreSQL 管理者アカウント

---

## 2. 環境構築

### 2.1 プロジェクトディレクトリ作成

```powershell
# プロジェクトルート作成
cd C:\Users\<YourUsername>\Desktop
mkdir MT5LINK
cd MT5LINK

# サブディレクトリ作成
New-Item -ItemType Directory -Force docs,sql,src,logs
```

### 2.2 Python仮想環境作成

```powershell
# 仮想環境作成
python -m venv .venv

# 仮想環境アクティベート（PowerShell）
.\.venv\Scripts\Activate.ps1

# pip更新
python -m pip install --upgrade pip

# 必要パッケージインストール
pip install psycopg[binary] MetaTrader5 python-dotenv
```

### 2.3 環境変数設定

`.env` ファイルを作成（プロジェクトルートに配置）:

```ini
# PostgreSQL接続情報
PGHOST=127.0.0.1
PGPORT=5432
PGUSER=mt5link_writer
PGPASSWORD=your_secure_password_here
PGDATABASE=mt5link_db

# MT5設定
MT5_LOGIN=12345678
MT5_PASSWORD=your_mt5_password
MT5_SERVER=YourBroker-Demo
```

⚠️ **重要**: `.env` ファイルは `.gitignore` に追加してリポジトリにコミットしないこと。

---

## 3. データベースセットアップ

### 3.1 データベース作成

```powershell
# PostgreSQL管理者として接続
psql -U postgres

# データベース作成
CREATE DATABASE mt5link_db WITH ENCODING 'UTF8';
\c mt5link_db

# 専用ユーザー作成
CREATE USER mt5link_writer WITH PASSWORD 'your_secure_password_here';
CREATE USER mt5link_reader WITH PASSWORD 'readonly_password_here';
```

### 3.2 スキーマ適用

```powershell
# 環境変数設定（PowerShell）
$env:PGHOST="127.0.0.1"
$env:PGPORT="5432"
$env:PGUSER="postgres"
$env:PGDATABASE="mt5link_db"
$env:PGPASSWORD="your_postgres_password"

# スキーマSQL実行
psql -f sql\mt5link_phase1_schema_full.sql
```

### 3.3 権限設定確認

```sql
-- mt5link_writer に書き込み権限
GRANT USAGE ON SCHEMA mt5link TO mt5link_writer;
GRANT INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA mt5link TO mt5link_writer;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA mt5link TO mt5link_writer;

-- mt5link_reader に読み取り権限
GRANT USAGE ON SCHEMA mt5link TO mt5link_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA mt5link TO mt5link_reader;
```

### 3.4 テーブル作成確認

```powershell
psql -c "\dt mt5link.*"
```

**期待される出力**:
```
              List of relations
 Schema  |        Name        | Type  |  Owner
---------+--------------------+-------+----------
 mt5link | mt5_account_info   | table | postgres
 mt5link | mt5_advanced_data  | table | postgres
 mt5link | mt5_market_rates   | table | postgres
 mt5link | mt5_positions      | table | postgres
 mt5link | mt5_symbol_info    | table | postgres
 mt5link | mt5_tick_data      | table | postgres
```

---

## 4. アプリケーションデプロイ

### 4.1 データ収集スクリプト配置

`src\mt5link_db_writer.py` を配置後、疎通確認:

```powershell
# 仮想環境がアクティブな状態で実行
python src\mt5link_db_writer.py
```

### 4.2 自動起動設定（オプション）

**Windowsタスクスケジューラで登録**:
1. タスクスケジューラを開く
2. 「基本タスクの作成」を選択
3. トリガー: システム起動時
4. 操作: プログラムの開始
   - プログラム: `C:\Users\<YourUsername>\Desktop\MT5LINK\.venv\Scripts\python.exe`
   - 引数: `src\mt5link_db_writer.py`
   - 開始場所: `C:\Users\<YourUsername>\Desktop\MT5LINK`

---

## 5. 動作確認

### 5.1 データ挿入確認

```powershell
# ローソク足データ確認（直近5件）
psql -c "SELECT symbol, timeframe, candle_time, close FROM mt5link.mt5_market_rates ORDER BY candle_time DESC LIMIT 5;"

# ティックデータ確認（直近5件）
psql -c "SELECT symbol, tick_time, bid, ask FROM mt5link.mt5_tick_data ORDER BY tick_time DESC LIMIT 5;"

# 拡張データ確認
psql -c "SELECT symbol, data_type, event_time FROM mt5link.mt5_advanced_data ORDER BY event_time DESC LIMIT 5;"
```

### 5.2 ログ確認

```powershell
# ログファイル確認（存在する場合）
Get-Content logs\mt5link.log -Tail 50
```

---

## 6. 日次運用

### 6.1 朝の起動チェック（平日 8:00）

```powershell
# プロセス稼働確認
Get-Process python | Where-Object { $_.Path -like "*MT5LINK*" }

# 直近データ確認
psql -c "SELECT MAX(inserted_at) as last_insert FROM mt5link.mt5_market_rates;"
```

### 6.2 夜間バックアップ（毎日 23:00）

```powershell
# PostgreSQLダンプ作成
$date = Get-Date -Format "yyyyMMdd"
pg_dump -U postgres mt5link_db | gzip > backups\mt5link_db_$date.sql.gz
```

### 6.3 ディスク容量監視

```powershell
# データベースサイズ確認
psql -c "SELECT pg_size_pretty(pg_database_size('mt5link_db'));"

# テーブルごとのサイズ
psql -c "SELECT schemaname, tablename, pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) AS size FROM pg_tables WHERE schemaname = 'mt5link' ORDER BY pg_total_relation_size(schemaname||'.'||tablename) DESC;"
```

---

## 7. トラブルシューティング

### 7.1 よくあるエラーと対処法

#### エラー: `psql: command not found`

**原因**: PostgreSQLコマンドラインツールがパスに含まれていない。

**対処**:
```powershell
# PostgreSQL binディレクトリをPATHに追加
$env:Path += ";C:\Program Files\PostgreSQL\14\bin"
```

永続化する場合はシステム環境変数に追加。

---

#### エラー: `permission denied for schema mt5link`

**原因**: データベースユーザーの権限不足。

**対処**:
```sql
-- postgres ユーザーで実行
GRANT USAGE ON SCHEMA mt5link TO mt5link_writer;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA mt5link TO mt5link_writer;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA mt5link TO mt5link_writer;
```

---

#### エラー: `relation "mt5link.mt5_market_rates" does not exist`

**原因**: スキーマSQLが未適用。

**対処**:
```powershell
psql -f sql\mt5link_phase1_schema_full.sql
```

---

#### エラー: `MT5 initialize() failed`

**原因**: MT5ターミナルが起動していない、またはPython APIが正しくインストールされていない。

**対処**:
1. MT5デスクトップアプリを起動
2. ログイン確認
3. Python仮想環境で再インストール:
   ```powershell
   pip install --upgrade MetaTrader5
   ```

---

#### エラー: `psycopg.OperationalError: connection refused`

**原因**: PostgreSQLサービスが停止しているか、接続情報が間違っている。

**対処**:
```powershell
# PostgreSQLサービス状態確認
Get-Service postgresql*

# サービス起動
Start-Service postgresql-x64-14
```

---

### 7.2 緊急時の連絡先

| 担当 | 役割 | 連絡先 |
|-----|-----|-------|
| DB管理者 | PostgreSQL障害対応 | db-admin@example.com |
| 開発チーム | アプリケーション障害 | dev-team@example.com |
| インフラ | サーバー障害 | infra@example.com |

---

### 7.3 ログ収集コマンド（障害報告時）

```powershell
# システム情報収集
$date = Get-Date -Format "yyyyMMdd_HHmmss"
$report = "troubleshoot_$date.txt"

"=== MT5LINK Troubleshooting Report ===" | Out-File $report
"Generated: $(Get-Date)" | Out-File $report -Append
"" | Out-File $report -Append

"--- Python Version ---" | Out-File $report -Append
python --version | Out-File $report -Append

"--- PostgreSQL Version ---" | Out-File $report -Append
psql --version | Out-File $report -Append

"--- Last 50 lines of application log ---" | Out-File $report -Append
Get-Content logs\mt5link.log -Tail 50 -ErrorAction SilentlyContinue | Out-File $report -Append

"--- Database Connection Test ---" | Out-File $report -Append
psql -c "SELECT version();" | Out-File $report -Append

"--- Recent Data Check ---" | Out-File $report -Append
psql -c "SELECT COUNT(*) FROM mt5link.mt5_market_rates WHERE inserted_at > NOW() - INTERVAL '1 hour';" | Out-File $report -Append

Write-Host "Report saved to: $report"
```

---

**文書バージョン**: 1.0  
**最終更新日**: 2026-02-18  
**作成者**: MT5LINK Operations Team
