# obsidian-temp

Obsidian Vault のテンプレート。**ノート（ドキュメント）は含まず、設定・プラグイン構成だけ**を持つ。
クローンして `task setup` を叩けば、同じプラグイン構成・同じ見た目の Vault が手元にできる。

APIキーなどのシークレットはリポジトリに一切入っていない。`.env` から注入する。

---

## クイックスタート

```bash
git clone <このリポジトリ> my-vault && cd my-vault
cp .env.example .env      # 使う予定のあるAPIキーだけ埋める（全部空でも動く）
task setup                # .obsidian/ を組み立て、プラグインとテーマを取得
```

あとは Obsidian で **「フォルダを Vault として開く」** からクローンしたフォルダを選ぶだけ。
初回起動時に「コミュニティプラグインを有効にするか」を聞かれたら許可する。

`task` を使わない場合は直接実行してもよい。

```bash
pwsh scripts/setup.ps1
```

```bash
bash scripts/setup.sh
```

---

## 何がどこにあるか

```
.
├── config/                     ← テンプレートの実体（ここが Git 管理下の正）
│   ├── plugins.json            プラグイン / テーマの一覧とバージョン
│   └── obsidian/               .obsidian/ に配る設定ファイル
│       ├── app.json 等         エディタ・外観・有効プラグインなど
│       └── plugins/<id>/
│           ├── data.json       シークレットを含まない設定 → そのままコピー
│           └── data.json.tpl   シークレットを含む設定 → ${VAR} を .env で置換
│
├── scripts/
│   ├── setup.ps1 / setup.sh    config/ + .env → .obsidian/ を生成
│   └── sync.ps1  / sync.sh     Obsidian で変えた設定を config/ に取り込む
│
├── .env.example                環境変数のサンプル（これをコピーして .env を作る）
├── .env                        ← Git 管理外。実際のAPIキーはここだけ
├── .obsidian/                  ← Git 管理外。setup が作る生成物。消してよい
│
├── assets/                     添付ファイル置き場（貼り付けた画像の保存先）
├── copilot/                    Copilot のチャット履歴 / プロンプト置き場
└── Taskfile.yml                タスク定義
```

**重要な原則:** `.obsidian/` は生成物であって、正ではない。
`.gitignore` 済みなので、壊れたら `task clean && task setup` で作り直せばよい。
テンプレートを変えたいときは `config/` を編集する。

---

## タスク一覧

| コマンド | 説明 |
| --- | --- |
| `task setup` | `config/` と `.env` から `.obsidian/` を組み立てる |
| `task setup:config` | 設定ファイルだけ入れ直す（プラグイン本体は再取得しない） |
| `task setup:force` | プラグイン / テーマも含めて再ダウンロードする |
| `task sync` | Obsidian 側で変えた設定を `config/` に取り込む |
| `task check` | コミット前のシークレット混入チェック |
| `task clean` | `.obsidian/` を削除する（`config/` と `.env` は消さない） |

---

## シークレットの扱い

このテンプレートは**他人に共有する前提**なので、APIキー・トークン・秘密鍵の類は
リポジトリに置かない。仕組みは次のとおり。

1. シークレットを含む設定は `config/obsidian/plugins/<id>/data.json.tpl` として置き、
   値の部分を `${COPILOT_OPENAI_API_KEY}` のようなプレースホルダにしてある。
2. `task setup` が `.env` を読み、`${VAR}` を実際の値に置換して
   `.obsidian/plugins/<id>/data.json` を生成する。
3. 生成先の `.obsidian/` は `.gitignore` 済みなので、値が Git に入ることはない。
4. `.env` 自体も `.gitignore` 済み（`.env.example` だけ追跡対象）。

対象になっている項目は `.env.example` を参照。主なものは以下。

| 変数 | 用途 |
| --- | --- |
| `COPILOT_*_API_KEY` | Copilot プラグインの各プロバイダのキー（OpenAI / Anthropic / Google / OpenRouter 等） |
| `COPILOT_CUSTOM_*` | 自前の OpenAI 互換エンドポイント（LiteLLM / Ollama / vLLM 等）。3つ全部埋めたときだけモデルが1件追加される |
| `OBSIDIAN_REST_API_KEY` | Local REST API のトークン。空ならプラグインが初回起動時に自動生成する |
| `GITHUB_TOKEN` | 任意。GitHub API のレート制限（60req/h）に当たる場合のみ |

### コミット前の確認

```bash
task check
```

APIキーらしき文字列（`sk-...`、`ghp_...`、`AIza...`、PEM 秘密鍵）が
追跡対象ファイルに混ざっていないか検査し、見つかれば失敗する。

### やってはいけないこと

- `.obsidian/plugins/*/data.json` を Git に追加しない。
  Copilot や Local REST API はここに**平文でキーを書き込む**。
- 設定を変えたときは `task sync` を使う。これは `.obsidian/` 直下の安全な設定ファイルだけを
  取り込み、プラグインの `data.json` には触らない。
  プラグイン設定を更新したいときは `config/obsidian/plugins/<id>/` を手で編集し、
  秘密情報は `${VAR}` に置き換えて `.env.example` に項目を足すこと。

---

## 含まれるプラグイン

`config/plugins.json` に定義。バージョンは GitHub Release のタグとして解決される
（`1.2.3` → `v1.2.3` の順に試し、どちらも無ければ latest にフォールバック）。

| ID | 用途 |
| --- | --- |
| `obsidian-git` | Vault を Git でバックアップ / 同期 |
| `copilot` | ノートに対する AI チャット・RAG |
| `smart-connections` / `smart-connections-visualizer` | 埋め込みによる関連ノート提示とその可視化 |
| `templater-obsidian` | テンプレート機能の強化 |
| `obsidian-tasks-plugin` | タスク管理（`TQ_*` プロパティ定義は `types.json` にあり） |
| `obsidian-outliner` / `obsidian-zoom` | アウトライン操作・特定見出しへのズーム |
| `obsidian-latex-suite` / `obsidian-tikzjax` | LaTeX 入力補助・TikZ 図の描画 |
| `obsidian-completr` | 単語 / LaTeX コマンドの補完 |
| `better-export-pdf` / `obsidian-pandoc` / `obsidian-enhancing-export` | PDF・各種形式へのエクスポート |
| `obsidian-custom-attachment-location` | 添付を `assets/<ノート名>/` に整理 |
| `obsidian-paste-image-rename` | 貼り付けた画像のリネーム |
| `obsidian-auto-link-title` / `url-into-selection` | URL 貼り付け時のタイトル自動取得 |
| `obsidian-style-settings` / `obsidian-hider` / `editor-width-slider` | 見た目の調整（Minimal テーマ向け） |
| `obsidian-icon-folder` | フォルダ / ファイルへのアイコン付与 |
| `reading-comments` | 読書メモ用のコメント機能 |
| `obsidian-local-rest-api` | 外部ツールから Vault を操作する REST API |
| `obsidian-textgenerator-plugin` | テンプレートベースの文章生成 |

テーマは **Minimal**（`kepano/obsidian-minimal`）。

> `obsidian-local-rest-api` と `obsidian-textgenerator-plugin` は
> **インストールはされるが有効化されていない**（`community-plugins.json` に載せていない）。
> ローカルにポートを開ける前者は、必要な人だけ設定画面から有効にする想定。

### プラグインを足す / バージョンを上げる

1. `config/plugins.json` の `plugins` に `{ "id", "repo", "version" }` を追記
   （`repo` は [obsidian-releases](https://github.com/obsidianmd/obsidian-releases/blob/master/community-plugins.json) で ID から引ける）
2. 有効化したいなら `config/obsidian/community-plugins.json` にも ID を追記
3. `task setup:force`

---

## 前提ツール

`task` を使う場合は Nix + direnv で環境を用意する。

### 1. Nix をインストールする

```bash
curl --proto '=https' --tlsv1.2 -sSf -L https://install.determinate.systems/nix | sh -s -- install
```

> **Determinate Systems 版を推奨。** `nix-command` と `flakes` が最初から有効なため、追加設定不要。

### 2. direnv を許可する

```bash
direnv allow
```

`flake.nix` の devShell に `task` / `mise` / `curl` / `jq` / `unzip` が入っている。

### Nix を使わない場合

必要なのは以下だけ。`task` 経由ではなくスクリプトを直接叩けばよい。

- **Windows**: PowerShell 7 以上（`pwsh`）
- **macOS / Linux**: `bash` + `curl` + `jq`（zip 配布プラグインがある場合は `unzip` も）
