#!/usr/bin/env python3
"""plan.json のとおりにノートを移動し、リンク・添付・frontmatter を追従させる。

移動そのものは簡単だが、移動によって静かに壊れるものが3つある。この3つを
まとめて面倒みるのがこのスクリプトの存在理由:

  1. [[wikilink]] — Obsidian は名前で解決するので、ファイル名を変えたときや
     移動後に同名ノートが複数できたときにリンクが切れる
  2. 添付 — custom-attachment-location の "./assets/${noteFileName}" は
     「ノートと同じ階層の assets/」を指すので、ノートが動けば添付も動かす必要がある
  3. frontmatter — 分類の結果を tags などに残すなら、既存の値を壊さずに混ぜる

使い方:
    python apply_plan.py plan.json --dry-run     # 何が起きるかだけ見る
    python apply_plan.py plan.json               # 実行
    python apply_plan.py plan.json --no-git      # git を使わず素の移動
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote, unquote

WIKILINK_RE = re.compile(r"(!?)\[\[([^\]\[]+?)\]\]")
MDLINK_RE = re.compile(r"(!?)\[([^\]]*)\]\(([^)\s]+)((?:\s+\"[^\"]*\")?)\)")
FENCE_RE = re.compile(r"^\s*(```|~~~)")


# ---------------------------------------------------------------------------
# frontmatter の読み書き
# ---------------------------------------------------------------------------
def split_frontmatter(text: str) -> tuple[list[str] | None, str]:
    """(frontmatter の行リスト, 本文) を返す。frontmatter が無ければ (None, 全文)。"""
    if not text.startswith("---"):
        return None, text
    lines = text.split("\n")
    if lines[0].strip() != "---":
        return None, text
    for i in range(1, len(lines)):
        if lines[i].strip() in ("---", "..."):
            return lines[1:i], "\n".join(lines[i + 1 :])
    return None, text


def parse_fm_lines(lines: list[str]) -> tuple[dict, list[str]]:
    """frontmatter 行を dict と「元のキー順」に分解する。

    キー順を保つのは、整理のたびに全ノートの frontmatter が並べ替わって
    巨大な差分になるのを避けるため。
    """
    data: dict = {}
    order: list[str] = []
    current: str | None = None
    for raw in lines:
        line = raw.rstrip()
        if not line.strip():
            continue
        if line.lstrip().startswith("- ") and current:
            item = line.lstrip()[2:].strip().strip("'\"")
            if not isinstance(data.get(current), list):
                data[current] = []
            data[current].append(item)
            continue
        m = re.match(r"^([A-Za-z_][\w \-]*):\s*(.*)$", line)
        if not m:
            continue
        key, value = m.group(1).strip(), m.group(2).strip()
        current = key
        if key not in order:
            order.append(key)
        if value == "":
            data[key] = []
        elif value.startswith("[") and value.endswith("]"):
            inner = value[1:-1].strip()
            data[key] = [v.strip().strip("'\"") for v in inner.split(",") if v.strip()]
        else:
            data[key] = value.strip("'\"")
    return data, order


def yaml_scalar(value: str) -> str:
    s = str(value)
    if s == "":
        return '""'
    if re.search(r"[:#\[\]{},&*!|>'\"%@`]", s) or s.strip() != s:
        return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return s


def render_frontmatter(data: dict, order: list[str]) -> str:
    keys = [k for k in order if k in data] + [k for k in data if k not in order]
    out = ["---"]
    for k in keys:
        v = data[k]
        if isinstance(v, list):
            out.append(f"{k}:")
            out.extend(f"  - {yaml_scalar(item)}" for item in v)
        else:
            out.append(f"{k}: {yaml_scalar(v)}")
    out.append("---")
    return "\n".join(out)


def merge_frontmatter(text: str, additions: dict) -> str:
    """既存の frontmatter を壊さずに値を足す。

    既にある値は上書きしない（ユーザーが手で書いたものが正）。リストは和集合を取る。
    """
    if not additions:
        return text

    fm_lines, body = split_frontmatter(text)
    data, order = parse_fm_lines(fm_lines) if fm_lines is not None else ({}, [])

    for key, value in additions.items():
        if isinstance(value, list):
            existing = data.get(key)
            if isinstance(existing, str):
                existing = [existing]
            existing = existing or []
            merged = list(existing)
            for item in value:
                if item not in merged:
                    merged.append(item)
            data[key] = merged
            if key not in order:
                order.append(key)
        else:
            if key not in data or data[key] in ("", [], None):
                data[key] = value
                if key not in order:
                    order.append(key)

    body = body.lstrip("\n")
    return render_frontmatter(data, order) + "\n" + body


# ---------------------------------------------------------------------------
# リンクの解決と書き換え
# ---------------------------------------------------------------------------
class LinkResolver:
    """移動前の状態でリンクを解決し、移動後の表記に変換する。

    Obsidian は [[名前]] を「vault 内で一意ならそのまま、衝突するならパス」で解決する。
    整理でフォルダに分けると同名ノートが同居しうるので、衝突したものだけパス表記に
    落とす。全部パス表記にするとノートが読みにくくなるので、必要な分だけ触る。
    """

    def __init__(self, old_paths: set[str], moves: dict[str, str]):
        self.moves = moves
        self.old_by_stem: dict[str, list[str]] = {}
        self.old_paths = old_paths
        for p in old_paths:
            self.old_by_stem.setdefault(Path(p).stem, []).append(p)

        self.new_paths = {moves.get(p, p) for p in old_paths}
        self.new_by_stem: dict[str, list[str]] = {}
        for p in self.new_paths:
            self.new_by_stem.setdefault(Path(p).stem, []).append(p)

    def resolve_old(self, target: str) -> str | None:
        """リンク文字列 -> 移動前のノートパス。解決できなければ None。"""
        t = target.strip().lstrip("./")
        for cand in (t, f"{t}.md"):
            if cand in self.old_paths:
                return cand
        hits = self.old_by_stem.get(t)
        if hits and len(hits) == 1:
            return hits[0]
        if hits:
            return sorted(hits)[0]
        return None

    def canonical(self, new_path: str) -> str:
        """移動後のノートを指す、最も短くて曖昧でない表記。"""
        stem = Path(new_path).stem
        if len(self.new_by_stem.get(stem, [])) <= 1:
            return stem
        return new_path[:-3] if new_path.endswith(".md") else new_path


def rewrite_links(text: str, note_old_dir: str, note_new_dir: str, resolver: LinkResolver) -> tuple[str, int]:
    """1ファイル分のリンクを書き換える。書き換えた件数も返す。"""
    changed = 0

    def fix_wiki(m: re.Match) -> str:
        nonlocal changed
        bang, inner = m.group(1), m.group(2)
        target, alias = (inner.split("|", 1) + [None])[:2] if "|" in inner else (inner, None)
        sub = ""
        core = target
        for sep in ("#", "^"):
            if sep in core:
                idx = core.index(sep)
                sub = core[idx:] + sub
                core = core[:idx]
        core = core.strip()
        if not core:
            return m.group(0)

        old = resolver.resolve_old(core)
        if old is None:
            return m.group(0)  # もともと壊れているリンクは触らない
        new = resolver.moves.get(old, old)
        canon = resolver.canonical(new)
        if canon == core:
            return m.group(0)
        changed += 1
        alias_part = f"|{alias}" if alias else ""
        return f"{bang}[[{canon}{sub}{alias_part}]]"

    def fix_md(m: re.Match) -> str:
        nonlocal changed
        bang, label, url, title = m.group(1), m.group(2), m.group(3), m.group(4)
        if "://" in url or url.startswith("#") or url.startswith("mailto:"):
            return m.group(0)
        raw = unquote(url)
        anchor = ""
        if "#" in raw:
            raw, anchor = raw.split("#", 1)
            anchor = "#" + anchor
        if not raw.endswith(".md"):
            return m.group(0)

        base = Path(note_old_dir) if note_old_dir else Path(".")
        old_target = (base / raw).as_posix().replace("./", "")
        old = resolver.resolve_old(old_target) or resolver.resolve_old(Path(raw).stem)
        if old is None:
            return m.group(0)
        new = resolver.moves.get(old, old)

        new_base = Path(note_new_dir) if note_new_dir else Path(".")
        try:
            rel = Path(new).relative_to(new_base).as_posix()
        except ValueError:
            up = "../" * len(new_base.parts) if note_new_dir else ""
            rel = up + new
        if rel == raw:
            return m.group(0)
        changed += 1
        return f"{bang}[{label}]({quote(rel)}{anchor}{title})"

    out_lines, in_fence = [], False
    for line in text.split("\n"):
        if FENCE_RE.match(line):
            in_fence = not in_fence
            out_lines.append(line)
            continue
        if in_fence:
            out_lines.append(line)
            continue
        line = WIKILINK_RE.sub(fix_wiki, line)
        line = MDLINK_RE.sub(fix_md, line)
        out_lines.append(line)
    return "\n".join(out_lines), changed


# ---------------------------------------------------------------------------
# 実行
# ---------------------------------------------------------------------------
def list_notes(root: Path, excludes: set[str], assets_dirname: str) -> set[str]:
    found = set()
    for p in root.rglob("*.md"):
        rel = p.relative_to(root)
        if any(part in excludes for part in rel.parts):
            continue
        if assets_dirname in rel.parts:
            continue
        found.add(rel.as_posix())
    return found


def git_available(root: Path) -> bool:
    if not (root / ".git").exists():
        return False
    try:
        r = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--is-inside-work-tree"],
            capture_output=True, text=True, timeout=30,
        )
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def tracked_files(root: Path) -> set[str] | None:
    """git が追跡しているファイルの集合。取得できなければ None。

    -z を使うのは、日本語ファイル名が \\343\\203\\241 のようにクォートされるのを避けるため。
    """
    try:
        r = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z"],
            capture_output=True, timeout=120,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    return {p.decode("utf-8", "replace") for p in r.stdout.split(b"\x00") if p}


def find_unrestorable(root: Path, paths: list[str], tracked: set[str] | None) -> list[str]:
    """移動しても `git reset --hard` で戻らないファイルを洗い出す。

    vault の .gitignore は音声・動画（*.wav, *.mp4 など）を除外していることが多い。
    git が追跡していないファイルは、移動したことを git が知らないので、取り消しても
    元の場所には戻らない。「取り消せると思っていたのに戻らなかった」が一番困るので、
    実行前に数えて伝える。
    """
    if tracked is None:
        return []
    return [p for p in paths if p not in tracked]


def attachment_files(root: Path, att_rel: str) -> list[str]:
    d = root / att_rel
    if not d.is_dir():
        return []
    return [p.relative_to(root).as_posix() for p in d.rglob("*") if p.is_file()]


def move_file(root: Path, src: str, dst: str, use_git: bool) -> None:
    (root / dst).parent.mkdir(parents=True, exist_ok=True)
    if use_git:
        r = subprocess.run(
            ["git", "-C", str(root), "mv", "--", src, dst],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if r.returncode == 0:
            return
        # 未追跡ファイルは git mv できない。素の移動にフォールバックする。
        print(f"  git mv 不可のため通常移動: {src} ({r.stderr.strip()})", file=sys.stderr)
    shutil.move(str(root / src), str(root / dst))


def validate(root: Path, plan: dict, notes: set[str], allow_unlisted: bool) -> list[str]:
    errors = []
    moves = plan.get("moves", [])
    keep = set(plan.get("keep", []))

    seen_from, seen_to = set(), set()
    for mv in moves:
        src, dst = mv.get("from"), mv.get("to")
        if not src or not dst:
            errors.append(f"from/to が欠けている項目があります: {mv}")
            continue
        if src not in notes:
            errors.append(f"移動元が存在しません: {src}")
        if src in seen_from:
            errors.append(f"移動元が重複しています: {src}")
        if dst in seen_to:
            errors.append(f"移動先が衝突しています: {dst}")
        if not dst.endswith(".md"):
            errors.append(f"移動先が .md ではありません: {dst}")
        if ".." in Path(dst).parts or Path(dst).is_absolute():
            errors.append(f"vault の外を指しています: {dst}")
        seen_from.add(src)
        seen_to.add(dst)

    for dst in seen_to:
        if dst in notes and dst not in seen_from:
            errors.append(f"移動先に既存ファイルがあります: {dst}")

    if not allow_unlisted:
        unlisted = sorted(notes - seen_from - keep)
        if unlisted:
            preview = ", ".join(unlisted[:8])
            more = f" ほか{len(unlisted) - 8}件" if len(unlisted) > 8 else ""
            errors.append(
                f"計画に含まれないノートが {len(unlisted)} 件あります（moves か keep に入れてください）: {preview}{more}"
            )
    return errors


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan")
    ap.add_argument("--vault-root", help="plan の vault_root を上書き")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-git", action="store_true", help="git mv を使わず通常移動する")
    ap.add_argument("--allow-unlisted", action="store_true", help="計画外のノートがあっても続行する")
    ap.add_argument("--report", default="reorg-report.json")
    args = ap.parse_args()

    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    root = Path(args.vault_root or plan.get("vault_root", ".")).resolve()
    assets_dirname = plan.get("assets_dirname", "assets")
    excludes = set(plan.get("excludes", [".obsidian", ".git", ".trash", ".smart-env", "copilot"]))

    if not root.is_dir():
        print(f"vault がありません: {root}", file=sys.stderr)
        return 1

    notes = list_notes(root, excludes, assets_dirname)
    errors = validate(root, plan, notes, args.allow_unlisted)
    if errors:
        print("計画に問題があります:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    moves = {mv["from"]: mv["to"] for mv in plan["moves"] if mv["from"] != mv["to"]}
    fm_updates = {mv["to"]: mv.get("frontmatter") for mv in plan["moves"] if mv.get("frontmatter")}
    resolver = LinkResolver(notes, moves)

    use_git = (not args.no_git) and git_available(root)
    print(f"vault: {root}")
    print(f"移動 {len(moves)} 件 / frontmatter 更新 {len(fm_updates)} 件 / git mv={'使う' if use_git else '使わない'}")

    # 一緒に動く添付のうち、git 管理外のもの（= 取り消しても戻らないもの）を数える
    moving_attachment_files: list[str] = []
    for src in moves:
        moving_attachment_files.extend(attachment_files(root, att_dir(src, assets_dirname)))
    ignored = find_unrestorable(root, moving_attachment_files, tracked_files(root)) if use_git else []
    if ignored:
        print(
            f"\n注意: 一緒に動かす添付のうち {len(ignored)} 件が git の管理外です"
            f"（.gitignore で音声・動画などを除外している vault でよく起きます）。\n"
            f"      これらは git reset --hard では元の場所に戻りません。\n"
            f"      例: {', '.join(ignored[:3])}\n"
            f"      不安なら先に vault ごとファイルコピーでバックアップを取ってください。"
        )

    if args.dry_run:
        print("\n-- 移動（dry-run） --")
        for src, dst in sorted(moves.items()):
            print(f"  {src}  ->  {dst}")
        attach = 0
        for src, dst in moves.items():
            if (root / att_dir(src, assets_dirname)).is_dir():
                attach += 1
        print(f"\n-- 添付ディレクトリ: {attach} 件が一緒に動きます --")

        touched = 0
        for rel in sorted(notes):
            new_rel = moves.get(rel, rel)
            text = (root / rel).read_text(encoding="utf-8")
            old_dir = str(Path(rel).parent) if "/" in rel else ""
            new_dir = str(Path(new_rel).parent) if "/" in new_rel else ""
            _, n = rewrite_links(text, old_dir, new_dir, resolver)
            if n:
                touched += 1
        print(f"-- リンク書き換えが発生するファイル: {touched} 件 --")
        print("\n実行するには --dry-run を外してください。")
        return 0

    # 1. 添付ディレクトリ（ノートを動かす前に、旧パスを見て移す）
    attach_moved = []
    for src, dst in moves.items():
        old_att = att_dir(src, assets_dirname)
        new_att = att_dir(dst, assets_dirname)
        if old_att == new_att or not (root / old_att).is_dir():
            continue
        (root / new_att).parent.mkdir(parents=True, exist_ok=True)
        if (root / new_att).exists():
            print(f"  添付の移動先が既にあります。スキップ: {new_att}", file=sys.stderr)
            continue
        # 添付も git mv で動かす。shutil で動かすと git からは「削除＋未追跡」に見え、
        # git reset --hard で元に戻せなくなる（未追跡ファイルは reset の対象外のため）。
        move_file(root, old_att, new_att, use_git)
        attach_moved.append({"from": old_att, "to": new_att})

    # 2. ノート本体
    for src, dst in sorted(moves.items()):
        move_file(root, src, dst, use_git)

    # 3. リンク書き換え（vault 全体。移動していないノートからのリンクも直す）
    link_edits = []
    for old_rel in sorted(notes):
        new_rel = moves.get(old_rel, old_rel)
        path = root / new_rel
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        old_dir = str(Path(old_rel).parent) if "/" in old_rel else ""
        new_dir = str(Path(new_rel).parent) if "/" in new_rel else ""
        updated, n = rewrite_links(text, old_dir, new_dir, resolver)
        if n:
            path.write_text(updated, encoding="utf-8")
            link_edits.append({"path": new_rel, "links_updated": n})

    # 4. frontmatter
    fm_edits = []
    for rel, additions in fm_updates.items():
        path = root / rel
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        updated = merge_frontmatter(text, additions)
        if updated != text:
            path.write_text(updated, encoding="utf-8")
            fm_edits.append(rel)

    # 5. 空になったディレクトリを片付ける
    # 移動元の親だけでなく vault 全体を深い順に見る。添付を動かすと assets/ 側にも
    # 空の階層が残るため、そこまで含めて掃除しないと Obsidian のファイルツリーに
    # 中身の無いフォルダが並ぶことになる。
    removed_dirs = []
    for _ in range(4):  # 空の親が連鎖するので数回まわす
        candidates = sorted(
            (p for p in root.rglob("*") if p.is_dir()),
            key=lambda p: len(p.parts),
            reverse=True,
        )
        removed_this_round = False
        for p in candidates:
            rel = p.relative_to(root)
            if any(part in excludes for part in rel.parts):
                continue
            try:
                if not any(p.iterdir()):
                    p.rmdir()
                    removed_dirs.append(rel.as_posix())
                    removed_this_round = True
            except OSError:
                pass
        if not removed_this_round:
            break

    report = {
        "vault_root": str(root),
        "used_git": use_git,
        "moves": [{"from": s, "to": d} for s, d in sorted(moves.items())],
        "attachments_moved": attach_moved,
        "link_edits": link_edits,
        "frontmatter_edits": fm_edits,
        "removed_empty_dirs": removed_dirs,
        "unrestorable_files_moved": ignored,
    }
    Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n移動 {len(moves)} 件")
    print(f"添付ディレクトリ {len(attach_moved)} 件")
    print(f"リンクを直したファイル {len(link_edits)} 件（計 {sum(e['links_updated'] for e in link_edits)} 箇所）")
    print(f"frontmatter を更新 {len(fm_edits)} 件")
    print(f"レポート -> {args.report}")
    if use_git:
        print("\n取り消すなら: git reset --hard  （コミット前に限る）")
        if ignored:
            print(f"  ただし git 管理外の {len(ignored)} 件は戻りません。手で戻す必要があります。")
    return 0


def att_dir(note_rel: str, assets_dirname: str) -> str:
    """ノートに対応する添付ディレクトリのパス（ノートと同階層の assets/<ノート名>）。"""
    p = Path(note_rel)
    parent = p.parent.as_posix()
    parent = "" if parent == "." else parent + "/"
    return f"{parent}{assets_dirname}/{p.stem}"


if __name__ == "__main__":
    raise SystemExit(main())
