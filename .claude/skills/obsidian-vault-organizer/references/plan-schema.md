# plan.json スキーマ

`apply_plan.py` が読む計画ファイルの形式。

## 全体構造

```json
{
  "vault_root": "/absolute/path/to/vault",
  "assets_dirname": "assets",
  "excludes": [".obsidian", ".git", ".trash", ".smart-env", "copilot"],
  "moves": [ ... ],
  "keep": [ ... ],
  "notes": "この計画の意図を書いておくと後で読み返せる"
}
```

| フィールド | 必須 | 既定値 | 意味 |
| --- | --- | --- | --- |
| `vault_root` | ○ | — | vault の絶対パス。`--vault-root` で上書きできる |
| `assets_dirname` | | `"assets"` | 添付ディレクトリの名前 |
| `excludes` | | 下記 | 走査から除外するディレクトリ名 |
| `moves` | ○ | — | 移動するノートの配列 |
| `keep` | | `[]` | 意図して動かさないノートのパス配列 |
| `notes` | | — | 自由記述。動作には影響しない |

`excludes` の既定値: `.obsidian`, `.git`, `.trash`, `.smart-env`, `copilot`

## moves の各要素

```json
{
  "from": "発話速度 アーキテクチャ.md",
  "to": "研究/発話速度/発話速度 アーキテクチャ.md",
  "frontmatter": {
    "tags": ["研究/発話速度"],
    "created": "2025-06-12"
  }
}
```

| フィールド | 必須 | 意味 |
| --- | --- | --- |
| `from` | ○ | vault root からの相対パス。実在しないとエラー |
| `to` | ○ | vault root からの相対パス。`.md` で終わること。既存ファイルと衝突するとエラー |
| `frontmatter` | | このノートに足す frontmatter。省略可 |

`from` と `to` が同じ要素は移動なしとして無視される（frontmatter だけ足したいときに使える）。

## 検証されること

`apply_plan.py` は実行前に次を確認し、1つでも引っかかれば **何もせずに終了する**。

- `from` が実在する
- `from` の重複がない
- `to` の重複がない
- `to` が既存ファイルと衝突しない（そのファイル自身が移動する場合を除く）
- `to` が `.md` で終わる
- `to` が vault の外（`..` や絶対パス）を指していない
- **vault 内の全ノートが `moves` か `keep` のいずれかに入っている**

最後の項目が一番重要で、「一部のノートだけ置き去りにする」事故を防ぐ。
意図的に一部だけ動かしたいときは `--allow-unlisted` を付ける。

## frontmatter のマージ規則

既存の値を壊さないことを優先する。ユーザーが手で書いたものが常に正。

| ケース | 挙動 |
| --- | --- |
| キーが存在しない | 追加する |
| キーが存在し、値が空（`""` / `[]` / なし） | 追加する |
| キーが存在し、値がある（スカラー） | **何もしない**（上書きしない） |
| キーが存在し、値がある（リスト） | 和集合を取る（重複は足さない） |

キーの並び順は元のファイルの順を保ち、新しいキーは末尾に足す。
整理のたびに全ノートの frontmatter が並べ替わって差分が膨らむのを避けるため。

## 書き方の例

### 例1: 日付ノートを年月でまとめる

ファイル名から日付が取れているものは `inventory.json` の `filename_date` に入っている。

```json
{
  "from": "【2025 10 09】進捗報告.md",
  "to": "研究/進捗報告/2025-10-09 進捗報告.md",
  "frontmatter": {"tags": ["研究/進捗報告"], "created": "2025-10-09"}
}
```

### 例2: 移動せず frontmatter だけ足す

```json
{
  "from": "README.md",
  "to": "README.md",
  "frontmatter": {"tags": ["meta"]}
}
```

`keep` に入れても同じく動かないが、`keep` は frontmatter を触らない。
「動かさないが frontmatter は整えたい」ときは `moves` に同一パスで書く。

### 例3: 分類できなかったものを退避

```json
{
  "from": "aaa.md",
  "to": "_inbox/aaa.md"
}
```

`_inbox/` に入れるものには tags を付けない。分類していないのに分類したことにすると、
後で見直すべきものが見えなくなる。

## reorg-report.json（出力）

`apply_plan.py` が実行後に書くファイル。`verify_vault.py --report` に渡すと、
移動前後のパス対応を踏まえた検証ができる。

```json
{
  "vault_root": "...",
  "used_git": true,
  "moves": [{"from": "...", "to": "..."}],
  "attachments_moved": [{"from": "assets/foo", "to": "研究/assets/foo"}],
  "link_edits": [{"path": "研究/bar.md", "links_updated": 3}],
  "frontmatter_edits": ["研究/bar.md"],
  "removed_empty_dirs": [],
  "unrestorable_files_moved": ["assets/FAメモ/grandma_noise.wav"]
}
```

`unrestorable_files_moved` は「一緒に動かしたが git が追跡していないファイル」。
`.gitignore` で `*.wav` `*.mp4` などを除外している vault では珍しくない。
これらは `git reset --hard` で元の場所に戻らないので、報告時に必ず件数を伝えること。
