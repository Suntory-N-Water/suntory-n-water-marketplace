#!/usr/bin/env python3
"""UserPromptSubmit フック: visual-html 上の未対応コメントを additionalContext に注入する。"""

import json
import os
import sys
from pathlib import Path
from typing import Any

from comments_shared import (
    OUTPUT_ROOT,
    format_unresolved_comments,
    html_path_for_comments,
    prune_old_sessions,
    read_comments_file,
    read_injected_ids,
    record_injected_ids,
    unresolved_annotations,
)


def is_same_or_nested(a: Path, b: Path) -> bool:
    a_res = a.resolve()
    b_res = b.resolve()
    if a_res == b_res:
        return True
    try:
        a_res.relative_to(b_res)
        return True
    except ValueError:
        pass
    try:
        b_res.relative_to(a_res)
        return True
    except ValueError:
        return False


def collect_unresolved(
    cwd: str | None,
    injected: set[str],
    root: Path = OUTPUT_ROOT,
) -> tuple[list[dict[str, Any]], int, list[Path]]:
    entries: list[dict[str, Any]] = []
    out_of_scope_count = 0
    unreadable_paths: list[Path] = []

    if not root.exists():
        return entries, out_of_scope_count, unreadable_paths

    cwd_path = Path(cwd) if cwd else None

    for comments_path in sorted(root.rglob("*.comments.json")):
        if any(part.startswith(".") for part in comments_path.relative_to(root).parts):
            continue
        try:
            comments = read_comments_file(comments_path)
        except Exception:
            unreadable_paths.append(comments_path)
            continue

        unresolved = unresolved_annotations(comments)
        if not unresolved:
            continue

        comment_cwd = comments.get("cwd")
        if cwd_path is not None and isinstance(comment_cwd, str) and comment_cwd:
            if not is_same_or_nested(cwd_path, Path(comment_cwd)):
                out_of_scope_count += len(unresolved)
                continue

        fresh = [a for a in unresolved if a.get("id") not in injected]
        if not fresh:
            continue

        entries.append(
            {
                "commentsPath": comments_path,
                "htmlPath": html_path_for_comments(comments_path),
                "title": comments.get("title"),
                "specPath": comments.get("specPath"),
                "sourcePath": comments.get("sourcePath"),
                "annotations": fresh,
            }
        )

    return entries, out_of_scope_count, unreadable_paths


def main() -> int:
    try:
        raw = sys.stdin.read().strip()
        payload = json.loads(raw) if raw else {}
        if not isinstance(payload, dict):
            payload = {}

        root = Path(os.environ.get("VISUAL_HTML_OUTPUT_ROOT", str(OUTPUT_ROOT)))
        session_dir = root / ".sessions"
        session_id = str(payload.get("session_id") or "default")
        cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) else None

        injected = read_injected_ids(session_id, session_dir)
        entries, out_of_scope_count, unreadable_paths = collect_unresolved(
            cwd, injected, root
        )

        if not entries and not unreadable_paths:
            return 0

        new_ids = [
            str(a["id"])
            for entry in entries
            for a in entry["annotations"]
            if a.get("id")
        ]
        record_injected_ids(session_id, new_ids, session_dir)
        prune_old_sessions(session_dir)

        resolve_script = Path(__file__).resolve().parent / "resolve_comment.py"
        context_text = format_unresolved_comments(
            entries,
            out_of_scope_count,
            unreadable_paths,
            resolve_script,
        )
        output = {
            "hookSpecificOutput": {
                "hookEventName": "UserPromptSubmit",
                "additionalContext": context_text,
            }
        }
        sys.stdout.write(json.dumps(output, ensure_ascii=False) + "\n")
        return 0
    except Exception as e:
        sys.stderr.write(f"[visual-html inject_comments] {e}\n")
        return 0


if __name__ == "__main__":
    sys.exit(main())
