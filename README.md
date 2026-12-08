# 汎用・新着論文収集アプリ (Collecting Papers)

ブラウザ上の UI から検索キーワード・除外ワード・優先論文誌・ウォッチ研究者・関連度スコアリング設定を自由にカスタマイズできる、新着論文収集 Web アプリケーションです。

OpenAlex API をデータソースとして使用するため、**API キーなし・無料**ですぐに利用できます。

## 主な機能

- **GUI での設定管理（ローカル保存）**
  - 複数の検索クエリの追加・編集・削除・ON/OFF 切り替え
  - ノイズ除外キーワードの設定（タイトル／アブストラクトに一致したら除外）
  - 関連度スコアリング設定（高加点 +5 / 中加点 +2 / 低加点 +1 / 優先ジャーナル・プレプリント +3 / ウォッチ研究者 +4）
  - 取得対象期間（直近 N 日間）、表示上限件数、OpenAlex Polite Pool 用 `mailto` の設定
  - YAML 設定ファイルのインポート／エクスポート
- **新着論文の自動収集・スコアリング・閲覧**
  - OpenAlex API からの自動取得（リトライ処理付き）と転置インデックス形式アブストラクトの復元
  - 重複除外・既読（収集済み）論文の除外・ノイズ除外・関連度スコア降順ソート
  - カード表示／テーブル表示の切り替え
  - `papers/YYYY-MM-DD.md` へのローカル保存と、ブラウザからの Markdown ダウンロード
- **日本語3行要約（任意機能）**
  - 環境変数 `GEMINI_API_KEY` またはサイドバーから Gemini API キーを設定した場合のみ、アブストラクトを日本語で3行要約します。
  - キー未設定の場合は英語アブストラクトをそのまま表示します。

## セキュリティ・プライバシー設計

このリポジトリはパブリック公開を前提としており、以下の個人設定・収集データ・シークレットは `.gitignore` により Git 管理対象から完全に除外されています。

- `config.local.yaml`（利用者のカスタム設定）
- `data/`（既読・収集済み論文 ID `data/collected_ids.json`）
- `papers/`（ローカル保存された Markdown レポート）
- `.env`（環境変数ファイル）

リポジトリには汎用サンプルである `config.example.yaml` のみが含まれます。

## セットアップ & 起動方法

### 1. リポジトリの取得と仮想環境の作成

```bash
git clone https://github.com/kkaakkeehh-beep/Collecting-Papers.git
cd Collecting-Papers

python -m venv .venv
# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate
```

### 2. 依存パッケージのインストール

```bash
pip install -r requirements.txt
```

### 3. アプリの起動

```bash
streamlit run app.py
```

ブラウザが開き、アプリが起動します。

### （任意）Gemini API による日本語要約を使う場合

環境変数 `GEMINI_API_KEY` を設定してから起動するか、起動後にアプリ左側のサイドバーへキーを入力してください（サイドバー入力値はセッション内のみ保持され、ファイルには保存されません）。

```powershell
# Windows PowerShell の例
$env:GEMINI_API_KEY="your-api-key"
streamlit run app.py
```

## 設定のカスタマイズ方法

1. 初回起動時は `config.example.yaml`（AI・再生可能エネルギー等のサンプル設定）がテンプレートとして読み込まれます。
2. 画面上部の **「⚙️ 設定管理」** タブを開き、検索クエリ・除外キーワード・スコアリング項目・取得期間などを編集します。
3. **「💾 設定を config.local.yaml に保存」** ボタンを押すと、ローカル専用の `config.local.yaml` に保存されます。次回以降はこの設定が自動で読み込まれます。
4. 設定のバックアップや別環境への移行には、同タブ内の **YAML エクスポート／インポート** 機能を利用できます。

## テストの実行

```bash
pytest -v
```
