# 汎用・新着論文収集アプリ (Collecting Papers)

ブラウザ上の UI から検索キーワード・除外ワード・優先論文誌・ウォッチ研究者・関連度スコアリング設定を自由にカスタマイズできる、新着論文収集 Web アプリケーションです。

OpenAlex API をデータソースとして使用するため、**API キーなし・無料**ですぐに利用できます。

- **🌐 Web 版（すぐ試せます）**: https://collectingpapers.streamlit.app/（サインイン不要・ブックマーク URL で設定保存可能）
- **☁️ GitHub Actions 自動収集**: 毎朝 9:00（JST）に自動収集＆Discord / Slack 通知（PC を起動していなくても稼働）
- **💻 ローカル版**: PC にダウンロードして起動すれば、ローカル保存・Windows タスクスケジューラ自動収集も利用可能

## 主な機能

- **GUI での設定管理 & ブックマーク URL**
  - 複数の検索クエリの追加・編集・削除・ON/OFF 切り替え
  - ノイズ除外キーワードの設定（タイトル／アブストラクトに一致したら除外）
  - 関連度スコアリング設定（高加点 +5 / 中加点 +2 / 低加点 +1 / 優先ジャーナル・プレプリント +3 / ウォッチ研究者 +4）
  - **分野別の代表的な論文誌・プレプリントのプリセット選択**＋自由入力
  - **設定ブックマーク URL**: 現在の設定を圧縮した URL パラメータ（`?cfg=...`）を生成し、ブラウザでブックマークするだけで次回アクセス時に自動復元（API キーや Webhook URL は含まれません）
  - YAML 設定ファイルのインポート／エクスポート
- **新着論文の収集・スコアリング・エクスポート**
  - OpenAlex API からの自動取得（リトライ処理・30分間キャッシュ付き）と転置インデックス形式アブストラクトの復元
  - 重複除外・既読（収集済み）論文の除外・ノイズ除外・関連度スコア降順ソート
  - カード表示／テーブル表示の切り替え
  - **Markdown（`.md`）および BibTeX（`.bib`）ダウンロード**（ローカル版では `papers/YYYY-MM-DD.md` への保存も対応）
- **日本語3行要約（任意・モデル変更＆オンデマンド対応）**
  - 環境変数 `GEMINI_API_KEY` またはサイドバーから Gemini API キーを設定した場合のみ動作します。
  - 使用する **Gemini モデル名**（デフォルト `gemini-2.5-flash`）や、収集時の **自動要約上限件数**（スコア上位 N 件・0 で自動要約オフ）をサイドバーや `config.yaml` から変更できます。
  - まだ要約されていない論文は、論文カードの **「✨ 日本語で要約」** ボタンから個別にオンデマンド要約できます（セッション内キャッシュ対応）。

## セキュリティ・プライバシー設計

このリポジトリはパブリック公開を前提としており、以下の個人設定・収集データ・シークレットは `.gitignore` により Git 管理対象から完全に除外されています。

- `config.local.yaml`（利用者のカスタム設定・Webhook URL 等）
- `data/`（既読・収集済み論文 ID `data/collected_ids.json`）
- `papers/`（ローカル保存された Markdown レポート）
- `.env`（環境変数ファイル）

---

## 使い方 1: GitHub Actions で毎朝自動収集する（推奨）

`.github/workflows/collect.yml` が含まれているため、PC を起動していなくても **毎日 日本時間 09:00（UTC 00:00）** および手動実行（Actions タブ → **Run workflow**）で自動収集できます。
既読 ID（`data/collected_ids.json`）は `actions/cache` で引き継がれるため、リポジトリに個人ログは一切コミットされません。

### 有効化手順
1. GitHub リポジトリの **Settings → Secrets and variables → Actions → New repository secret** を開きます。
2. 必要に応じて以下の Secrets を登録します（**すべて任意**。未設定の項目はスキップされエラーになりません）：

| Secret 名 | 必須 | 用途 |
| --- | --- | --- |
| `COLLECT_CONFIG_YAML` | 任意 | アプリの「YAML エクスポート」で出力した設定 YAML の中身（未設定時は `config.example.yaml` を使用） |
| `GEMINI_API_KEY` | 任意 | Gemini API キー（設定時のみ日本語3行要約を実行） |
| `DISCORD_WEBHOOK_URL` | 任意 | Discord 通知用 Webhook URL |
| `SLACK_WEBHOOK_URL` | 任意 | Slack 通知用 Incoming Webhook URL |

3. リポジトリの **Actions** タブで **Daily Paper Collection** を有効化し、**Run workflow** から手動テスト実行できます。生成された Markdown レポートは各実行ページの **Artifacts** からもダウンロードできます。

---

## 使い方 2: Web 版（Streamlit Community Cloud）

- 公開中のアプリ: https://collectingpapers.streamlit.app/
- 自分でデプロイする場合は [Streamlit Community Cloud](https://share.streamlit.io/) で `app.py` を指定してデプロイするだけです（自動で **Web モード** として起動します）。
- 本番デプロイを軽量化するため、本番依存は `requirements.txt`、テスト用依存（`pytest`）は `requirements-dev.txt` に分離しています。

---

## 使い方 3: ローカル PC にダウンロードして使う

### かんたん起動（Windows）
Web 版の **「自動収集アプリ (DL)」** タブから現在の設定を同梱した ZIP（`collecting-papers-local.zip`）を直接ダウンロードするか、リポジトリをクローンして [`scripts/start_app.bat`](scripts/start_app.bat) をダブルクリックするだけで起動します。

### 手動セットアップ（Windows / macOS / Linux）

```bash
git clone https://github.com/kkaakkeehh-beep/Collecting-Papers.git
cd Collecting-Papers

python -m venv .venv
# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

# アプリ実行用パッケージのインストール
pip install -r requirements.txt
# （開発・テストを実行する場合はこちら）
pip install -r requirements-dev.txt

streamlit run app.py
```

### ヘッドレス自動収集 & ローカル定期実行

```powershell
# 手動実行（papers/YYYY-MM-DD.md へ保存＆通知）
.\.venv\Scripts\python.exe auto_collect.py

# ドライラン（保存・既読更新・通知を行わず確認）
.\.venv\Scripts\python.exe auto_collect.py --dry-run

# Windows タスクスケジューラへ毎日 08:00 実行を登録
.\scripts\register_windows_task.ps1 -Time "08:00"
```

---

## テストの実行

```bash
pip install -r requirements-dev.txt
pytest -v
```
