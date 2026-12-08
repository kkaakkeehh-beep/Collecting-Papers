# 汎用・新着論文収集アプリ (Collecting Papers)

ブラウザ上の UI から検索キーワード・除外ワード・優先論文誌・ウォッチ研究者・関連度スコアリング設定を自由にカスタマイズできる、新着論文収集 Web アプリケーションです。

OpenAlex API をデータソースとして使用するため、**API キーなし・無料**ですぐに利用できます。

- **🌐 Web 版**: ブラウザを開くだけで検索・スコアリング・Markdown ダウンロードが可能（Streamlit Community Cloud 公開対応）
- **💻 ローカル版**: PC にダウンロードして起動すれば、ローカル保存に加えて **毎朝の自動収集（`auto_collect.py`）＆ Discord / Slack 通知** が利用可能

## 主な機能

- **GUI での設定管理**
  - 複数の検索クエリの追加・編集・削除・ON/OFF 切り替え
  - ノイズ除外キーワードの設定（タイトル／アブストラクトに一致したら除外）
  - 関連度スコアリング設定（高加点 +5 / 中加点 +2 / 低加点 +1 / 優先ジャーナル・プレプリント +3 / ウォッチ研究者 +4）
  - **分野別の代表的な論文誌・プレプリントのプリセット選択**（Nature, Science, arXiv, NeurIPS, PRL, Lancet, bioRxiv など）＋自由入力
  - 取得対象期間（直近 N 日間）、表示上限件数、OpenAlex Polite Pool 用 `mailto` の設定
  - YAML 設定ファイルのインポート／エクスポート
- **新着論文の収集・スコアリング・閲覧**
  - OpenAlex API からの自動取得（リトライ処理付き）と転置インデックス形式アブストラクトの復元
  - 重複除外・既読（収集済み）論文の除外・ノイズ除外・関連度スコア降順ソート
  - カード表示／テーブル表示の切り替え
  - `papers/YYYY-MM-DD.md` へのローカル保存と、ブラウザからの Markdown ダウンロード
- **日本語3行要約（任意機能）**
  - 環境変数 `GEMINI_API_KEY` またはサイドバーから Gemini API キーを設定した場合のみ、アブストラクトを日本語で3行要約します。
  - キー未設定の場合は英語アブストラクトをそのまま表示します。
- **定期自動収集 & 通知（ローカル版）**
  - `auto_collect.py` によるヘッドレス自動収集（`papers/YYYY-MM-DD.md` へ保存＋既読更新）
  - Discord / Slack Webhook による新着上位論文の自動通知

## セキュリティ・プライバシー設計

このリポジトリはパブリック公開を前提としており、以下の個人設定・収集データ・シークレットは `.gitignore` により Git 管理対象から完全に除外されています。

- `config.local.yaml`（利用者のカスタム設定・Webhook URL 等）
- `data/`（既読・収集済み論文 ID `data/collected_ids.json`）
- `papers/`（ローカル保存された Markdown レポート）
- `.env`（環境変数ファイル）

また、Streamlit Community Cloud などの共有環境で稼働する場合は自動で **Web モード** になり、サーバー上のディスクへ設定や既読履歴を一切保存しません（ブラウザセッション内のみ保持＋YAML エクスポートで持ち運び可能）。

---

## 使い方 1: Web 版として公開する（Streamlit Community Cloud）

1. [Streamlit Community Cloud](https://share.streamlit.io/) に GitHub アカウントでログインします。
2. **「New app」** からこのリポジトリ（`kkaakkeehh-beep/Collecting-Papers`）、ブランチ `main`、メインファイル `app.py` を選択してデプロイします。
3. 自動で **Web モード** として起動します（明示的に切り替えたい場合は環境変数 `APP_MODE=web` または `APP_MODE=local` を設定できます）。

---

## 使い方 2: ローカル PC にダウンロードして使う（自動収集対応）

### かんたん起動（Windows）
リポジトリをクローンまたは ZIP ダウンロードし、[`scripts/start_app.bat`](scripts/start_app.bat) をダブルクリックするだけで、仮想環境の作成・パッケージ導入・アプリ起動まで自動で行われます。

### 手動セットアップ（Windows / macOS / Linux）

```bash
git clone https://github.com/kkaakkeehh-beep/Collecting-Papers.git
cd Collecting-Papers

python -m venv .venv
# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
streamlit run app.py
```

### ヘッドレス自動収集（`auto_collect.py`）

UI を開かずに `config.local.yaml` を使って自動収集・Markdown 保存・Webhook 通知を実行できます。

```powershell
# 通常実行（papers/YYYY-MM-DD.md へ保存＆通知）
.\.venv\Scripts\python.exe auto_collect.py

# テスト実行（保存・既読更新・通知を行わず結果のみ表示）
.\.venv\Scripts\python.exe auto_collect.py --dry-run

# 対象期間を一時的に14日間に上書き
.\.venv\Scripts\python.exe auto_collect.py --days 14
```

### 毎朝の自動収集をスケジュール登録する

#### Windows（タスクスケジューラ）
PowerShell から付属スクリプトを実行するだけで、毎日指定時刻に自動収集が走るようになります。

```powershell
# 毎日 08:00 に自動収集を実行するよう登録
.\scripts\register_windows_task.ps1 -Time "08:00"

# 解除したい場合
.\scripts\register_windows_task.ps1 -Unregister
```

#### macOS / Linux（cron 例）
```cron
0 8 * * * cd /path/to/Collecting-Papers && .venv/bin/python auto_collect.py >> data/auto_collect.log 2>&1
```

### Discord / Slack Webhook 通知の設定（任意）

ローカル版の「⚙️ 設定管理」タブ下部の通知設定欄に Webhook URL を入力して `config.local.yaml` に保存するか、環境変数 `DISCORD_WEBHOOK_URL` / `SLACK_WEBHOOK_URL` を設定すると、`auto_collect.py` 実行時に新着上位論文が自動通知されます。

### （任意）Gemini API による日本語要約を使う場合

```powershell
$env:GEMINI_API_KEY="your-api-key"
streamlit run app.py
# または自動収集時
.\.venv\Scripts\python.exe auto_collect.py
```

---

## テストの実行

```bash
pytest -v
```
