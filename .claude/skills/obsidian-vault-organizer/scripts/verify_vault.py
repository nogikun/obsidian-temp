#!/usr/bin/env python3
"""整理の前後を突き合わせて、壊したものが無いか確かめる。

「うまくいったように見える」と「実際に無事」は別物なので、機械的に確認できることは
機械で確認する。特に見るのは次の4点:

  1. ノートが消えていないか（件数と、移動前の全ノートの行き先）
  2. 新たに壊れたリンクが無いか（整理前から壊れていたものは責任範囲外）
  3. 添付が迷子になっていないか
  4. 空ディレクトリが残っていないか

使い方:
    python verify_vault.py VAULT_ROOT --baseline inventory-before.json
    python verify_vault.py VAULT_ROOT --baseline inventory-before.json --report reorg-report.json
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from scan_vault import (  # noqa: E402
    DEFAULT_EXCLUDES,
    find_broken_links,
    scan,
)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("vault_root")
    ap.add_argument("--baseline", required=True, help="整理前に取った inventory.json")
    ap.add_argument("--report", help="apply_plan.py が出した reorg-report.json")
    ap.add_argument("--assets-dirname", default="assets")
    ap.add_argument("--json-out", help="検証結果の書き出し先")
    args = ap.parse_args()

    root = Path(args.vault_root).resolve()
    before = json.loads(Path(args.baseline).read_text(encoding="utf-8"))
    excludes = set(before.get("excludes") or DEFAULT_EXCLUDES)

    result = scan(root, excludes, args.assets_dirname)
    after_notes = result["notes"]

    before_notes = before["notes"]
    before_paths = {n["path"] for n in before_notes}
    after_paths = {n["path"] for n in after_notes}

    moves = {}
    if args.report and Path(args.report).exists():
        rep = json.loads(Path(args.report).read_text(encoding="utf-8"))
        moves = {m["from"]: m["to"] for m in rep.get("moves", [])}

    # 1. 消えたノート: 移動前にあって、移動先にも元の場所にも無いもの
    lost = []
    for p in sorted(before_paths):
        dest = moves.get(p, p)
        if dest not in after_paths and p not in after_paths:
            lost.append(p)

    appeared = sorted(after_paths - {moves.get(p, p) for p in before_paths} - before_paths)

    # 2. 新たに壊れたリンク
    before_broken = {(b["from"], b["target"]) for b in before.get("broken_links", [])}
    # 移動元パスで記録されているので、移動先に読み替えて比較する
    before_broken_mapped = {(moves.get(f, f), t) for f, t in before_broken}
    after_broken = {(b["from"], b["target"]) for b in find_broken_links(after_notes)}
    newly_broken = sorted(after_broken - before_broken_mapped)
    fixed = sorted(before_broken_mapped - after_broken)

    # 3. 迷子の添付
    attach_by_note = {}
    for ad in result["attachment_dirs"]:
        parent = Path(ad).parent.parent.as_posix()
        parent = "" if parent == "." else parent
        stem = Path(ad).name
        key = f"{parent}/{stem}.md" if parent else f"{stem}.md"
        attach_by_note[key] = ad
    all_orphans = sorted(ad for note, ad in attach_by_note.items() if note not in after_paths)
    # 整理前から迷子だったものは、この作業で壊したものではない。壊れたリンクと同じ扱いで、
    # 「新たに迷子になったもの」だけを問題として数える（元からの分は参考情報として出す）。
    baseline_orphans = {Path(o).name for o in before.get("orphan_attachments", [])}
    orphans = [o for o in all_orphans if Path(o).name not in baseline_orphans]
    pre_existing_orphans = [o for o in all_orphans if Path(o).name in baseline_orphans]

    # 4. 空ディレクトリ
    empty_dirs = []
    for d in root.rglob("*"):
        if not d.is_dir():
            continue
        rel = d.relative_to(root)
        if any(part in excludes for part in rel.parts):
            continue
        if not any(d.iterdir()):
            empty_dirs.append(rel.as_posix())

    # git 側から見た整合性（追跡漏れ・意図しない削除）
    git_status = None
    if (root / ".git").exists():
        try:
            r = subprocess.run(
                ["git", "-C", str(root), "status", "--porcelain"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
            )
            if r.returncode == 0:
                lines = [ln for ln in r.stdout.split("\n") if ln.strip()]
                git_status = {
                    "renamed": sum(1 for ln in lines if ln.startswith("R")),
                    "modified": sum(1 for ln in lines if ln.startswith(" M") or ln.startswith("M")),
                    "deleted": sum(1 for ln in lines if ln.startswith(" D") or ln.startswith("D")),
                    "untracked": sum(1 for ln in lines if ln.startswith("??")),
                }
        except (OSError, subprocess.SubprocessError):
            pass

    ok = not lost and not newly_broken and not orphans

    out = {
        "vault_root": str(root),
        "note_count_before": len(before_notes),
        "note_count_after": len(after_notes),
        "lost_notes": lost,
        "unexpected_new_notes": appeared,
        "newly_broken_links": [{"from": f, "target": t} for f, t in newly_broken],
        "links_fixed": [{"from": f, "target": t} for f, t in fixed],
        "pre_existing_broken_links": len(before_broken),
        "newly_orphaned_attachments": orphans,
        "pre_existing_orphan_attachments": pre_existing_orphans,
        "empty_dirs": empty_dirs,
        "git_status": git_status,
        "ok": ok,
    }
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"ノート数: {len(before_notes)} -> {len(after_notes)}")
    print(f"消えたノート: {len(lost)}")
    if lost:
        for p in lost[:10]:
            print(f"  - {p}")
    print(f"新たに壊れたリンク: {len(newly_broken)}")
    for f, t in newly_broken[:10]:
        print(f"  - {f} -> [[{t}]]")
    print(f"（参考）整理前から壊れていたリンク: {len(before_broken)} / うち直ったもの: {len(fixed)}")
    print(f"新たに迷子になった添付: {len(orphans)}")
    for o in orphans[:10]:
        print(f"  - {o}")
    if pre_existing_orphans:
        print(f"（参考）整理前から迷子だった添付: {len(pre_existing_orphans)}")
    print(f"空ディレクトリ: {len(empty_dirs)}")
    if git_status:
        print(f"git: renamed={git_status['renamed']} modified={git_status['modified']} "
              f"deleted={git_status['deleted']} untracked={git_status['untracked']}")
    print()
    print("OK: 壊れたものはありません。" if ok else "要確認: 上の項目を見てください。")
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
