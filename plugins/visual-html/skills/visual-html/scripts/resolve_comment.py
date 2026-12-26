#!/usr/bin/env python3
"""visual-html のコメントを解決済み(resolved: true)にする CLI。

使い方: python3 resolve_comment.py <id> [<id> ...]
"""

import os
import sys
import urllib.parse
from pathlib import Path

from comments_shared import (
    OUTPUT_ROOT,
    api_request,
    doc_param_for_html,
    ensure_server,
    html_path_for_comments,
    read_comments_file,
)


def build_doc_index(root: Path) -> dict[str, str]:
    index: dict[str, str] = {}
    if not root.exists():
        return index
    for comments_path in root.rglob("*.comments.json"):
        if any(part.startswith(".") for part in comments_path.relative_to(root).parts):
            continue
        try:
            comments = read_comments_file(comments_path)
        except Exception:
            continue
        doc = doc_param_for_html(html_path_for_comments(comments_path), root)
        if doc is None:
            continue
        for ann in comments.get("annotations", []):
            cid = ann.get("id")
            if isinstance(cid, str) and cid:
                index[cid] = doc
    return index


def resolve_one(cid: str, port: int, index: dict[str, str]) -> bool:
    doc = index.get(cid)
    if doc is None:
        sys.stderr.write(f"id が見つかりません: {cid}\n")
        return False
    query = urllib.parse.urlencode({"doc": doc, "id": cid})
    status, _ = api_request(port, "PATCH", f"/api/comments?{query}", {"resolved": True})
    if status != 200:
        sys.stderr.write(f"解決済みにできませんでした ({status}): {cid}\n")
        return False
    sys.stdout.write(f"解決済みにしました: {cid}\n")
    return True


def main(argv: list[str]) -> int:
    ids = argv[1:]
    if not ids:
        sys.stderr.write("使い方: resolve_comment.py <id> [<id> ...]\n")
        return 1
    root = Path(os.environ.get("VISUAL_HTML_OUTPUT_ROOT", str(OUTPUT_ROOT)))
    port = ensure_server(root)
    if port is None:
        sys.stderr.write("コメント保存サーバーを起動できませんでした\n")
        return 1
    index = build_doc_index(root)
    all_ok = True
    for cid in ids:
        ok = resolve_one(cid, port, index)
        all_ok = all_ok and ok
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
