# MT5LINK - MetaTrader 5 Database Integration

MT5からリアルタイム市場データを取得し、PostgreSQLデータベースに格納するシステム（Phase 1）

## 📁 プロジェクト構造

```
MT5LINK/
├── docs/                           # ドキュメント
│   ├── mt5link-phase1-spec-final.md       # 仕様書
│   └── mt5link-phase1-runbook.md          # 運用手順書
├── sql/                            # SQLスクリプト
│   └── mt5link_phase1_schema_full.sql     # DB定義
├── src/                            # ソースコード
│   └── mt5link_db_writer.py               # DB書き込みテンプレート
├── venv/                           # Python仮想環境
├── .env.sample                     # 環境変数サンプル
├── .gitignore                      # Git除外設定
└── README.md                       # このファイル
```

## 🚀 クイックスタート

### 1. リポジトリクローン / ダウンロード

```powershell
cd C:\Users\<YourUsername>\Desktop
git clone <repository-url> MT5LINK
cd MT5LINK
```

### 2. Python環境準備

```powershell
# 既存のvenvをアクティベート
.\venv\Scripts\Activate.ps1

# または新規作成する場合
# python -m venv .venv
# .\.venv\Scripts\Activate.ps1

# パッケージインストール
pip install psycopg[binary] MetaTrader5 python-dotenv
```

### 3. 環境変数設定

```powershell
# .env.sample をコピーして編集
Copy-Item .env.sample .env
notepad .env
```

### 4. PostgreSQLセットアップ

```powershell
# 環境変数設定
$env:PGHOST="127.0.0.1"
$env:PGPORT="5432"
$env:PGUSER="postgres"
$env:PGDATABASE="mt5link_db"

# スキーマ適用
psql -f sql\mt5link_phase1_schema_full.sql
```

### 5. 動作確認

```powershell
# DB接続テスト
python src\mt5link_db_writer.py

# テーブル確認
psql -c "\dt mt5link.*"
```

## 📚 ドキュメント

- **[仕様書](docs/mt5link-phase1-spec-final.md)**: システムアーキテクチャとDB設計
- **[運用手順書](docs/mt5link-phase1-runbook.md)**: セットアップとトラブルシューティング

## 🛠️ 技術スタック

- **Python**: 3.10+
- **PostgreSQL**: 14+
- **MetaTrader 5**: Windows版
- **主要ライブラリ**:
  - `psycopg3`: PostgreSQLドライバ
  - `MetaTrader5`: MT5 Python API
  - `python-dotenv`: 環境変数管理

## 📊 データベーステーブル

| テーブル名 | 説明 |
|-----------|------|
| `mt5_market_rates` | ローソク足データ（OHLC） |
| `mt5_tick_data` | ティックデータ |
| `mt5_symbol_info` | シンボル情報 |
| `mt5_account_info` | アカウント残高 |
| `mt5_positions` | ポジション情報 |
| `mt5_advanced_data` | 拡張データ（JSONB） |

## 🔒 セキュリティ

- `.env` ファイルは絶対にリポジトリにコミットしない
- データベースユーザーは最小権限の原則に従う
- パスワードは強固なものを使用

## 🐛 トラブルシューティング

### よくあるエラー

#### `psql: command not found`

PostgreSQL binディレクトリをPATHに追加:

```powershell
$env:Path += ";C:\Program Files\PostgreSQL\14\bin"
```

#### `ModuleNotFoundError: No module named 'psycopg'`

仮想環境をアクティベートしてからインストール:

```powershell
.\venv\Scripts\Activate.ps1
pip install psycopg[binary]
```

#### `MT5 initialize() failed`

1. MT5デスクトップアプリを起動
2. アカウントにログイン
3. Pythonスクリプトを再実行

## 📝 ライセンス

このプロジェクトは内部使用を目的としています。

## 👥 コントリビューター

MT5LINK Development Team (2026)

---

**バージョン**: 1.0.0  
**最終更新**: 2026-02-18
