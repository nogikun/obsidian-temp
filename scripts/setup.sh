#!/usr/bin/env bash
# =============================================================================
# config/ と .env から .obsidian/ を組み立てる（macOS / Linux）
#
#   1. .env を読み込む（無ければ .env.example からコピー）
#   2. config/obsidian/*.json を .obsidian/ にコピー
#   3. config/plugins.json のプラグイン / テーマを GitHub Release から取得
#   4. 各プラグインの data.json を配置（*.tpl は ${VAR} を .env の値で置換）
#
# 依存: bash, curl, jq（unzip は zip 配布のプラグインがある場合のみ）
#       nix devshell に入っていれば全部揃っている。
#
# 使い方:
#   ./scripts/setup.sh                # 通常
#   ./scripts/setup.sh --skip-download # 設定ファイルだけ入れ直す
#   ./scripts/setup.sh --force         # プラグイン本体も再取得する
# =============================================================================
set -euo pipefail

SKIP_DOWNLOAD=0
FORCE=0
for arg in "$@"; do
  case "$arg" in
    --skip-download) SKIP_DOWNLOAD=1 ;;
    --force)         FORCE=1 ;;
    -h|--help)       sed -n '2,20p' "$0"; exit 0 ;;
    *) echo "不明なオプション: $arg" >&2; exit 1 ;;
  esac
done

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG_DIR="$ROOT/config"
SRC_DIR="$CONFIG_DIR/obsidian"
DEST_DIR="$ROOT/.obsidian"

step() { printf '\033[36m==> %s\033[0m\n' "$*"; }
info() { printf '\033[90m    %s\033[0m\n' "$*"; }
warn() { printf '\033[33m  ! %s\033[0m\n' "$*"; }

for cmd in curl jq; do
  command -v "$cmd" >/dev/null 2>&1 || { echo "$cmd が必要です" >&2; exit 1; }
done

# -----------------------------------------------------------------------------
# .env
# -----------------------------------------------------------------------------
if [[ ! -f "$ROOT/.env" ]]; then
  warn '.env が無いので .env.example からコピーします（キーは空のまま）'
  cp "$ROOT/.env.example" "$ROOT/.env"
fi

env_count=0
while IFS= read -r line || [[ -n "$line" ]]; do
  line="${line#"${line%%[![:space:]]*}"}"          # 先頭の空白を除去
  [[ -z "$line" || "$line" == \#* ]] && continue
  [[ "$line" != *=* ]] && continue
  key="${line%%=*}"; val="${line#*=}"
  key="${key%"${key##*[![:space:]]}"}"             # 末尾の空白を除去
  val="${val#"${val%%[![:space:]]*}"}"
  val="${val%"${val##*[![:space:]]}"}"
  [[ "$val" == \"*\" || "$val" == \'*\' ]] && val="${val:1:${#val}-2}"
  export "$key=$val"
  env_count=$((env_count + 1))
done < "$ROOT/.env"
step ".env を読み込みました（${env_count} 変数）"

# ${VAR} を .env の値で置換（未定義は空文字、JSON 文字列としてエスケープ）
expand_template() {
  local file="$1" content var val
  content="$(cat "$file")"
  for var in $(grep -oE '\$\{[A-Za-z_][A-Za-z0-9_]*\}' "$file" | sort -u | tr -d '${}'); do
    val="${!var-}"
    val="${val//\\/\\\\}"
    val="${val//\"/\\\"}"
    content="${content//\$\{${var}\}/${val}}"
  done
  printf '%s' "$content"
}

# テンプレート展開後の後始末（空欄のまま残すと壊れる項目を落とす）
jq_filter_for() {
  case "$1" in
    copilot)
      echo 'del(.["$comment"]) | .activeModels |= map(select((.name // "") != "") | del(.["$comment"]))' ;;
    obsidian-local-rest-api)
      echo 'del(.["$comment"]) | if (.apiKey // "") == "" then del(.apiKey) else . end' ;;
    *)
      echo 'del(.["$comment"])' ;;
  esac
}

# -----------------------------------------------------------------------------
# GitHub Release
# -----------------------------------------------------------------------------
GH_TOKEN="${GITHUB_TOKEN:-}"
gh_api() {
  local url="$1"
  if [[ -n "$GH_TOKEN" ]]; then
    curl -fsSL -H "User-Agent: obsidian-vault-template" -H "Authorization: Bearer $GH_TOKEN" "$url"
  else
    curl -fsSL -H "User-Agent: obsidian-vault-template" "$url"
  fi
}

# 標準出力に release JSON を返す
get_release() {
  local repo="$1" version="$2" tag
  for tag in "$version" "v$version"; do
    if gh_api "https://api.github.com/repos/$repo/releases/tags/$tag" 2>/dev/null; then
      return 0
    fi
  done
  warn "$repo : タグ '$version' が見つからないので latest を使います"
  gh_api "https://api.github.com/repos/$repo/releases/latest"
}

# Release のアセット（アーカイブ以外）を取得。アーカイブしか無い場合は展開する。
save_assets() {
  local release_json="$1" target="$2" url name tmp
  mkdir -p "$target"

  local plain
  plain="$(jq -r '.assets[] | select(.name | test("\\.(zip|tar\\.gz|tgz)$") | not) | "\(.name)\t\(.browser_download_url)"' <<<"$release_json")"

  if [[ -n "$plain" ]]; then
    while IFS=$'\t' read -r name url; do
      [[ -z "$name" ]] && continue
      curl -fsSL -H "User-Agent: obsidian-vault-template" -o "$target/$name" "$url"
      printf '%s ' "$name"
    done <<<"$plain"
    return 0
  fi

  url="$(jq -r '[.assets[] | select(.name | endswith(".zip"))][0].browser_download_url // empty' <<<"$release_json")"
  [[ -z "$url" ]] && { warn "ダウンロードできるアセットがありません"; return 1; }
  command -v unzip >/dev/null 2>&1 || { warn "unzip が必要です"; return 1; }
  tmp="$(mktemp -t obsidian-plugin.XXXXXX).zip"
  curl -fsSL -H "User-Agent: obsidian-vault-template" -o "$tmp" "$url"
  unzip -oq "$tmp" -d "$target"
  rm -f "$tmp"
  printf '%s ' "$(basename "$url")"
}

# -----------------------------------------------------------------------------
# 1. ルート設定ファイル
# -----------------------------------------------------------------------------
step '.obsidian/ に設定ファイルを配置'
mkdir -p "$DEST_DIR"
for f in "$SRC_DIR"/*.json; do
  [[ -e "$f" ]] || continue
  cp "$f" "$DEST_DIR/"
  info "$(basename "$f")"
done

# -----------------------------------------------------------------------------
# 2. プラグイン本体 + テーマ
# -----------------------------------------------------------------------------
MANIFEST="$CONFIG_DIR/plugins.json"

if [[ "$SKIP_DOWNLOAD" == 1 ]]; then
  step 'プラグイン / テーマのダウンロードはスキップ（--skip-download）'
else
  step "プラグインを取得（$(jq '.plugins | length' "$MANIFEST") 個）"
  while IFS=$'\t' read -r id repo version; do
    dir="$DEST_DIR/plugins/$id"
    if [[ -f "$dir/main.js" && "$FORCE" != 1 ]]; then
      info "$id : 取得済みなのでスキップ"
      continue
    fi
    if ! release="$(get_release "$repo" "$version")"; then
      warn "$id : Release の取得に失敗"
      continue
    fi
    names="$(save_assets "$release" "$dir")" || { warn "$id : アセットの取得に失敗"; continue; }
    info "$id $(jq -r '.tag_name' <<<"$release") : $names"
  done < <(jq -r '.plugins[] | "\(.id)\t\(.repo)\t\(.version)"' "$MANIFEST")

  theme_name="$(jq -r '.theme.name'    "$MANIFEST")"
  theme_repo="$(jq -r '.theme.repo'    "$MANIFEST")"
  theme_ver="$(jq -r '.theme.version'  "$MANIFEST")"
  step "テーマを取得（$theme_name）"
  theme_dir="$DEST_DIR/themes/$theme_name"
  if [[ -f "$theme_dir/theme.css" && "$FORCE" != 1 ]]; then
    info "$theme_name : 取得済みなのでスキップ"
  elif release="$(get_release "$theme_repo" "$theme_ver")"; then
    names="$(save_assets "$release" "$theme_dir")" || warn "テーマのアセット取得に失敗"
    info "$theme_name $(jq -r '.tag_name' <<<"$release") : ${names:-}"
  else
    warn 'テーマの取得に失敗'
  fi
fi

# -----------------------------------------------------------------------------
# 3. プラグイン設定（data.json / data.json.tpl）
# -----------------------------------------------------------------------------
step 'プラグイン設定を配置'
if [[ -d "$SRC_DIR/plugins" ]]; then
  for d in "$SRC_DIR"/plugins/*/; do
    [[ -d "$d" ]] || continue
    id="$(basename "$d")"
    target="$DEST_DIR/plugins/$id"
    mkdir -p "$target"
    if [[ -f "$d/data.json.tpl" ]]; then
      expand_template "$d/data.json.tpl" | jq "$(jq_filter_for "$id")" > "$target/data.json"
      info "$id/data.json（テンプレート展開）"
    elif [[ -f "$d/data.json" ]]; then
      cp "$d/data.json" "$target/data.json"
      info "$id/data.json"
    fi
  done
fi

echo
printf '\033[32m%s\033[0m\n' 'セットアップ完了。Obsidian の「フォルダを Vault として開く」で次を開いてください:'
printf '\033[32m  %s\033[0m\n' "$ROOT"
