#!/usr/bin/env python3
"""Vault 内の Markdown ノートを走査して、分類に必要な情報を一括で集める。

ノートを1つずつ読むと 200 ファイルで簡単にコンテキストが尽きる。このスクリプトは
「分類の判断に効く情報」だけを抜き出して JSON にまとめ、標準出力には人間（と LLM）が
一覧で眺められるダイジェストを出す。まずダイジェストで全体像を掴み、判断に迷う
ノートだけ実ファイルを読む、という進め方を想定している。

使い方:
    python scan_vault.py VAULT_ROOT -o inventory.json
    python scan_vault.py VAULT_ROOT -o inventory.json --digest-out digest.tsv
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

# Obsidian やツールが管理する領域。ノートではないので走査対象から外す。
DEFAULT_EXCLUDES = [
    ".obsidian",
    ".git",
    ".trash",
    ".smart-env",
    ".direnv",
    "node_modules",
    "copilot",
]

# 添付ファイル置き場。ノートと一緒に動かす対象であって、分類対象ではない。
ATTACHMENT_DIRNAME = "assets"

FENCE_RE = re.compile(r"^\s*(```|~~~)")
WIKILINK_RE = re.compile(r"!?\[\[([^\]\[]+?)\]\]")
MDLINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
TAG_RE = re.compile(r"(?:^|\s)#([^\s#\[\]{}(),.;:!?'\"]+)")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
INLINE_CODE_RE = re.compile(r"`[^`]*`")

# 【2025 10 09】/ 2025-10-09 / 2025_10_09 / 20251009 などの日付らしき並び
DATE_IN_NAME_RE = re.compile(r"(20\d{2})[\s_\-/年.]*(\d{1,2})[\s_\-/月.]*(\d{1,2})?")


# ---------------------------------------------------------------------------
# frontmatter
# ---------------------------------------------------------------------------
def parse_frontmatter(text: str) -> tuple[dict, str]:
    """先頭の YAML frontmatter を素朴に読む。

    PyYAML を前提にしたくないので、Obsidian で実際に使われる範囲
    （スカラー、インラインリスト、ブロックリスト）だけを解釈する。
    解釈できなかった行は無視するが、frontmatter の存在自体は記録する。
    """
    if not text.startswith("---"):
        return {}, text

    lines = text.split("\n")
    if lines[0].strip() != "---":
        return {}, text

    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() in ("---", "..."):
            end = i
            break
    if end is None:
        return {}, text

    data: dict = {}
    current_key: str | None = None
    for raw in lines[1:end]:
        line = raw.rstrip()
        if not line.strip():
            continue
        if line.lstrip().startswith("- ") and current_key:
            item = line.lstrip()[2:].strip().strip("'\"")
            data.setdefault(current_key, [])
            if isinstance(data[current_key], list):
                data[current_key].append(item)
            continue
        m = re.match(r"^([A-Za-z_][\w \-]*):\s*(.*)$", line)
        if not m:
            continue
        key, value = m.group(1).strip(), m.group(2).strip()
        current_key = key
        if value == "":
            data[key] = []
        elif value.startswith("[") and value.endswith("]"):
            inner = value[1:-1].strip()
            data[key] = [v.strip().strip("'\"") for v in inner.split(",") if v.strip()]
        else:
            data[key] = value.strip("'\"")

    body = "\n".join(lines[end + 1 :])
    return data, body


# ---------------------------------------------------------------------------
# 本文の解析
# ---------------------------------------------------------------------------
def strip_code(body: str) -> str:
    """コードブロック / インラインコードを落とす。

    コード中の `#include` や `[[i]]` をタグやリンクと誤認すると、分類の手がかりが
    ノイズで埋まる。抽出前に一律で落としておく。
    """
    out, in_fence = [], False
    for line in body.split("\n"):
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if not in_fence:
            out.append(INLINE_CODE_RE.sub(" ", line))
    return "\n".join(out)


def split_wikilink(target: str) -> tuple[str, str | None]:
    """[[note#heading|alias]] を (note, alias) に割る。"""
    alias = None
    if "|" in target:
        target, alias = target.split("|", 1)
        alias = alias.strip()
    target = target.split("#")[0].split("^")[0].strip()
    return target, alias


def extract(body: str) -> dict:
    clean = strip_code(body)

    headings = []
    for line in body.split("\n"):
        m = HEADING_RE.match(line)
        if m:
            headings.append(m.group(2).strip())

    links_out, embeds = [], []
    for m in WIKILINK_RE.finditer(clean):
        target, _ = split_wikilink(m.group(1))
        if not target:
            continue
        is_embed = m.group(0).startswith("!")
        (embeds if is_embed else links_out).append(target)

    md_links = []
    for m in MDLINK_RE.finditer(clean):
        url = m.group(1)
        if "://" in url or url.startswith("#"):
            continue
        md_links.append(url)

    tags = [t for t in TAG_RE.findall(clean) if not t.isdigit()]

    # 見出し・空行・引用記号を除いた最初の実文。ノートの主題が一番出やすい。
    excerpt_lines = []
    for line in clean.split("\n"):
        s = line.strip().lstrip(">").strip()
        if not s or s.startswith("#") or s.startswith("---") or s.startswith("|"):
            continue
        excerpt_lines.append(s)
        if sum(len(x) for x in excerpt_lines) > 400:
            break

    return {
        "headings": headings,
        "links_out": links_out,
        "embeds": embeds,
        "md_links": md_links,
        "tags": sorted(set(tags)),
        "excerpt": " ".join(excerpt_lines)[:400],
    }


def date_from_name(stem: str) -> str | None:
    m = DATE_IN_NAME_RE.search(stem)
    if not m:
        return None
    year, month, day = m.group(1), m.group(2), m.group(3)
    try:
        y, mo = int(year), int(month)
        if not (1 <= mo <= 12):
            return None
        if day:
            d = int(day)
            if not (1 <= d <= 31):
                return f"{y:04d}-{mo:02d}"
            return f"{y:04d}-{mo:02d}-{d:02d}"
        return f"{y:04d}-{mo:02d}"
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# git の日付
# ---------------------------------------------------------------------------
def git_dates(root: Path) -> dict[str, dict]:
    """全ファイルの初回コミット日 / 最終コミット日を1回の git log で集める。

    ファイルごとに git log を呼ぶと数百回のプロセス起動になる。履歴を新しい順に
    1度なめて、初出＝最終更新、最後に見た＝作成、として拾う。
    """
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "log", "--format=%x00%aI", "--name-only"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
    except (OSError, subprocess.SubprocessError):
        return {}
    if proc.returncode != 0:
        return {}

    dates: dict[str, dict] = {}
    current: str | None = None
    for line in proc.stdout.split("\n"):
        if line.startswith("\x00"):
            current = line[1:].strip()
            continue
        path = line.strip()
        if not path or current is None:
            continue
        entry = dates.get(path)
        if entry is None:
            dates[path] = {"modified": current, "created": current}
        else:
            entry["created"] = current  # 履歴を遡るほど古い日付で上書きされる
    return dates


# ---------------------------------------------------------------------------
# 走査
# ---------------------------------------------------------------------------
def is_excluded(rel: Path, excludes: set[str]) -> bool:
    return any(part in excludes for part in rel.parts)


def scan(root: Path, excludes: set[str], attachment_dirname: str) -> dict:
    notes: list[dict] = []
    other_files: list[str] = []
    attachment_dirs: list[str] = []

    for dirpath, dirnames, filenames in os.walk(root):
        d = Path(dirpath)
        rel_dir = d.relative_to(root)
        dirnames[:] = [x for x in dirnames if x not in excludes]

        if rel_dir.name == attachment_dirname:
            for sub in dirnames:
                attachment_dirs.append((rel_dir / sub).as_posix())
            dirnames[:] = []
            continue

        for fn in filenames:
            rel = (rel_dir / fn) if rel_dir != Path(".") else Path(fn)
            if is_excluded(rel, excludes):
                continue
            if not fn.lower().endswith(".md"):
                other_files.append(rel.as_posix())
                continue

            path = d / fn
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                other_files.append(rel.as_posix())
                continue

            fm, body = parse_frontmatter(text)
            info = extract(body)
            stem = Path(fn).stem
            note_dir = rel_dir.as_posix() if rel_dir != Path(".") else ""

            notes.append(
                {
                    "path": rel.as_posix(),
                    "dir": note_dir,
                    "stem": stem,
                    "bytes": len(text.encode("utf-8")),
                    "lines": text.count("\n") + 1,
                    "has_frontmatter": bool(fm),
                    "frontmatter": fm,
                    "title": (info["headings"][0] if info["headings"] else stem),
                    "headings": info["headings"][:12],
                    "excerpt": info["excerpt"],
                    "tags": info["tags"],
                    "links_out": sorted(set(info["links_out"])),
                    "embeds": sorted(set(info["embeds"])),
                    "md_links": sorted(set(info["md_links"])),
                    "filename_date": date_from_name(stem),
                }
            )

    return {"notes": notes, "other_files": other_files, "attachment_dirs": attachment_dirs}


def find_broken_links(notes: list[dict]) -> list[dict]:
    """Obsidian の解決規則（stem 一致 / パス一致）でリンク先が無いものを拾う。

    移動によって「新たに壊れたリンク」を後で判定するための基準値になるので、
    整理前の時点で既に壊れているものも隠さず記録する。
    """
    by_stem: dict[str, list[str]] = {}
    by_path: set[str] = set()
    for n in notes:
        by_stem.setdefault(n["stem"], []).append(n["path"])
        by_path.add(n["path"])
        by_path.add(n["path"][:-3])  # 拡張子なしのパス指定

    broken = []
    for n in notes:
        for target in n["links_out"]:
            t = target.strip()
            if t in by_stem or t in by_path or f"{t}.md" in by_path:
                continue
            broken.append({"from": n["path"], "target": target})
    return broken


def digest_rows(notes: list[dict]) -> list[str]:
    rows = ["path\tdate\tbytes\ttags\theadings\texcerpt"]
    for n in sorted(notes, key=lambda x: x["path"]):
        rows.append(
            "\t".join(
                [
                    n["path"],
                    n["filename_date"] or n.get("created", "")[:10] or "",
                    str(n["bytes"]),
                    ",".join(n["tags"][:5]),
                    " / ".join(n["headings"][:4]),
                    n["excerpt"][:160].replace("\t", " "),
                ]
            )
        )
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("vault_root")
    ap.add_argument("-o", "--out", default="inventory.json", help="全情報を書き出す JSON")
    ap.add_argument("--digest-out", help="ダイジェスト TSV の書き出し先（省略時は標準出力のみ）")
    ap.add_argument("--exclude", action="append", default=[], help="追加で除外するディレクトリ名")
    ap.add_argument("--assets-dirname", default=ATTACHMENT_DIRNAME)
    ap.add_argument("-q", "--quiet", action="store_true", help="標準出力へのダイジェストを抑制")
    args = ap.parse_args()

    root = Path(args.vault_root).resolve()
    if not root.is_dir():
        print(f"ディレクトリがありません: {root}", file=sys.stderr)
        return 1

    excludes = set(DEFAULT_EXCLUDES) | set(args.exclude)
    result = scan(root, excludes, args.assets_dirname)
    notes = result["notes"]

    dates = git_dates(root)
    for n in notes:
        gd = dates.get(n["path"])
        if gd:
            n["created"] = gd["created"]
            n["modified"] = gd["modified"]
        else:
            st = (root / n["path"]).stat()
            n["created"] = datetime.fromtimestamp(st.st_ctime, timezone.utc).isoformat()
            n["modified"] = datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat()

    # 添付ディレクトリとノートの対応。custom-attachment-location の
    # "./assets/${noteFileName}" 設定では、ノートと同じ階層の assets/ を見る。
    attach_by_note: dict[str, str] = {}
    for ad in result["attachment_dirs"]:
        parent = str(Path(ad).parent.parent.as_posix())
        parent = "" if parent == "." else parent
        stem = Path(ad).name
        key = f"{parent}/{stem}.md" if parent else f"{stem}.md"
        attach_by_note[key] = ad
    for n in notes:
        n["attachment_dir"] = attach_by_note.get(n["path"])

    orphan_attachments = sorted(set(result["attachment_dirs"]) - set(attach_by_note.values()))
    broken = find_broken_links(notes)
    top_dirs = sorted({(n["dir"].split("/")[0] if n["dir"] else "(root)") for n in notes})

    inventory = {
        "vault_root": str(root),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "is_git_repo": bool(dates) or (root / ".git").exists(),
        "excludes": sorted(excludes),
        "stats": {
            "note_count": len(notes),
            "total_bytes": sum(n["bytes"] for n in notes),
            "notes_at_root": sum(1 for n in notes if not n["dir"]),
            "top_level_dirs": top_dirs,
            "with_frontmatter": sum(1 for n in notes if n["has_frontmatter"]),
            "attachment_dir_count": len(result["attachment_dirs"]),
            "orphan_attachment_count": len(orphan_attachments),
            "broken_link_count": len(broken),
            "other_file_count": len(result["other_files"]),
        },
        "orphan_attachments": orphan_attachments,
        "broken_links": broken,
        "other_files": sorted(result["other_files"]),
        "notes": sorted(notes, key=lambda x: x["path"]),
    }

    Path(args.out).write_text(json.dumps(inventory, ensure_ascii=False, indent=2), encoding="utf-8")

    rows = digest_rows(notes)
    if args.digest_out:
        Path(args.digest_out).write_text("\n".join(rows) + "\n", encoding="utf-8")

    s = inventory["stats"]
    print(f"# vault: {root}")
    print(
        f"# notes={s['note_count']} root直下={s['notes_at_root']} "
        f"frontmatterあり={s['with_frontmatter']} 添付={s['attachment_dir_count']} "
        f"既存の壊れたリンク={s['broken_link_count']} md以外={s['other_file_count']}"
    )
    print(f"# 既存トップレベル: {', '.join(s['top_level_dirs'])}")
    print(f"# 詳細 -> {args.out}")
    if not args.quiet:
        print()
        print("\n".join(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
