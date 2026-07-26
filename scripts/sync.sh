#!/usr/bin/env bash
# =============================================================================
# Obsidian で変更した設定を config/ に取り込む（テンプレート更新用）
#
# .obsidian/ 直下の設定ファイルのうち、シークレットを含まないものだけを
# config/obsidian/ にコピーバックする。
#
# プラグインの data.json は「APIキーが混ざりうる」ため意図的に対象外。
# 更新したいときは config/obsidian/plugins/<id>/ を手で編集し、
# 秘密情報は ${VAR} にして .env.example に項目を足すこと。
#
# 取り込み対象外（ユーザー固有 / 端末固有のため）:
#   workspace.json, workspace-mobile.json, hotkeys.json
# =============================================================================
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC_DIR="$ROOT/.obsidian"
DEST_DIR="$ROOT/config/obsidian"

TRACKED=(
  app.json
  appearance.json
  community-plugins.json
  core-plugins.json
  graph.json
  types.json
  webviewer.json
)

if [[ ! -d "$SRC_DIR" ]]; then
  printf '\033[33m%s\033[0m\n' '.obsidian/ がありません。先に `task setup` を実行してください。'
  exit 1
fi

for name in "${TRACKED[@]}"; do
  if [[ -f "$SRC_DIR/$name" ]]; then
    cp "$SRC_DIR/$name" "$DEST_DIR/$name"
    printf '\033[90m    %s\033[0m\n' "$name"
  fi
done

echo
printf '\033[32m%s\033[0m\n' '取り込み完了。`git diff config/` で内容を確認してからコミットしてください。'
printf '\033[90m%s\033[0m\n'  'プラグインの data.json は対象外です（APIキー混入を防ぐため）。'
