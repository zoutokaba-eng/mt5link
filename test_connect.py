import MetaTrader5 as mt5

# 1. MT5との接続を開始する
print("MT5に接続しています...")
initialized = mt5.initialize()

# 2. 接続できたかどうかのチェック
if not initialized:
    print("❌ MT5の初期化（接続）に失敗しました。")
    print("エラー内容:", mt5.last_error())
    quit() # プログラムを終了する

print("✅ MT5への接続に成功しました！")

# 3. 接続先（MT5）の情報を取得して表示してみる
terminal_info = mt5.terminal_info()
if terminal_info != None:
    print("--- ターミナル情報 ---")
    print(f"MT5のバージョン: {terminal_info.build}")
    print(f"接続先の会社: {terminal_info.company}")
    print(f"自動売買が許可されているか: {terminal_info.trade_allowed}")
    print("----------------------")

# 4. 最後に必ず通信を終了する（お作法）
mt5.shutdown()
print("通信を終了しました。")
