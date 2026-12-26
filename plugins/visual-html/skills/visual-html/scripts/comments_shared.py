#!/usr/bin/env python3
"""visual-html のコメント管理・ローカルサーバー連携で共有するユーティリティ。"""

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

OUTPUT_ROOT = Path.home() / ".cache" / "visual-html"
PREFERRED_PORT = 8791
SERVER_STATE_PATH = OUTPUT_ROOT / ".server.json"
SESSION_DIR = OUTPUT_ROOT / ".sessions"
HEALTH_SERVICE_NAME = "visual-html-comments-server"
SESSION_RETENTION_SECONDS = 7 * 24 * 60 * 60
QUOTE_LIMIT = 80


def comments_path_for_html(html_path: Path) -> Path:
    return html_path.with_suffix(".comments.json")


def html_path_for_comments(comments_path: Path) -> Path:
    name = comments_path.name
    if name.endswith(".comments.json"):
        return comments_path.with_name(name[: -len(".comments.json")] + ".html")
    return comments_path.with_suffix(".html")


def doc_param_for_html(html_path: Path, root: Path = OUTPUT_ROOT) -> str | None:
    try:
        rel = html_path.resolve().relative_to(root.resolve())
    except ValueError:
        return None
    return rel.as_posix()


def resolve_doc_path(doc: str, root: Path = OUTPUT_ROOT) -> Path | None:
    if not doc or "\x00" in doc or not doc.endswith(".html"):
        return None
    normalized = Path(doc)
    if normalized.is_absolute():
        return None
    if any(part in ("..", "") or part.startswith(".") for part in normalized.parts):
        return None
    root_resolved = root.resolve()
    candidate = (root_resolved / normalized).resolve()
    try:
        candidate.relative_to(root_resolved)
    except ValueError:
        return None
    return candidate


def read_comments_file(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"version": 1, "annotations": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"コメントファイルの形式が不正です: {path}")
    annotations = data.get("annotations")
    result: dict[str, Any] = {
        "version": 1,
        "annotations": annotations if isinstance(annotations, list) else [],
    }
    for key in ("cwd", "specPath", "sourcePath", "title"):
        val = data.get(key)
        if isinstance(val, str) and val:
            result[key] = val
    return result


def write_comments_file(path: Path, comments: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=str(path.parent),
        prefix=f".{path.name}.",
        suffix=".tmp",
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(comments, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def unresolved_annotations(comments: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        a
        for a in comments.get("annotations", [])
        if isinstance(a, dict) and a.get("resolved") is not True
    ]


def read_server_state(state_path: Path = SERVER_STATE_PATH) -> dict[str, int] | None:
    try:
        if not state_path.exists():
            return None
        data = json.loads(state_path.read_text(encoding="utf-8"))
        port = data.get("port")
        pid = data.get("pid")
        if isinstance(port, int) and isinstance(pid, int):
            return {"port": port, "pid": pid}
    except (OSError, json.JSONDecodeError, ValueError):
        return None
    return None


def is_own_server(port: int, timeout: float = 0.4) -> bool:
    url = f"http://127.0.0.1:{port}/api/health"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            if resp.status != 200:
                return False
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("service") == HEALTH_SERVICE_NAME
    except Exception:
        return False


def find_healthy_port(state_path: Path = SERVER_STATE_PATH) -> int | None:
    state = read_server_state(state_path)
    if state is not None and is_own_server(state["port"]):
        return state["port"]
    if (state is None or state["port"] != PREFERRED_PORT) and is_own_server(
        PREFERRED_PORT
    ):
        return PREFERRED_PORT
    return None


def ensure_server(root: Path = OUTPUT_ROOT) -> int | None:
    state_path = root / ".server.json"
    running = find_healthy_port(state_path)
    if running is not None:
        return running

    server_script = Path(__file__).resolve().parent / "comments_server.py"
    env = os.environ.copy()
    env["VISUAL_HTML_OUTPUT_ROOT"] = str(root)
    try:
        subprocess.Popen(
            [sys.executable, str(server_script)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            close_fds=True,
            env=env,
        )
    except OSError:
        return None

    for _ in range(20):
        time.sleep(0.1)
        port = find_healthy_port(state_path)
        if port is not None:
            return port
    return None


def api_request(
    port: int,
    method: str,
    path_and_query: str,
    payload: dict[str, Any] | None = None,
    timeout: float = 2.0,
) -> tuple[int, Any]:
    url = f"http://127.0.0.1:{port}{path_and_query}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
            return resp.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(body) if body else {}
        except json.JSONDecodeError:
            parsed = {"error": body}
        return e.code, parsed


def session_file_path(session_id: str, session_dir: Path = SESSION_DIR) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", session_id)[:128] or "default"
    return session_dir / f"{safe}.json"


def read_injected_ids(session_id: str, session_dir: Path = SESSION_DIR) -> set[str]:
    try:
        path = session_file_path(session_id, session_dir)
        if not path.exists():
            return set()
        data = json.loads(path.read_text(encoding="utf-8"))
        ids = data.get("injectedIds", [])
        return {i for i in ids if isinstance(i, str)}
    except Exception:
        return set()


def record_injected_ids(
    session_id: str,
    ids: list[str],
    session_dir: Path = SESSION_DIR,
) -> None:
    if not ids:
        return
    known = read_injected_ids(session_id, session_dir)
    known.update(ids)
    path = session_file_path(session_id, session_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_comments_file(path, {"injectedIds": sorted(known)})


def prune_old_sessions(session_dir: Path = SESSION_DIR) -> None:
    try:
        if not session_dir.exists():
            return
        threshold = time.time() - SESSION_RETENTION_SECONDS
        for entry in session_dir.iterdir():
            if entry.is_file() and entry.stat().st_mtime < threshold:
                entry.unlink(missing_ok=True)
    except OSError:
        pass


def truncate(text: str, limit: int = QUOTE_LIMIT) -> str:
    collapsed = re.sub(r"\s+", " ", text).strip()
    return f"{collapsed[:limit]}…" if len(collapsed) > limit else collapsed


def format_unresolved_comments(
    entries: list[dict[str, Any]],
    out_of_scope_count: int,
    unreadable_paths: list[Path],
    resolve_script: Path,
) -> str:
    total = sum(len(e["annotations"]) for e in entries)
    lines: list[str] = []
    if total > 0:
        lines.append(
            f"ユーザーが visual-html のブラウザ画面で書いた未対応コメントが {total} 件あります。"
        )
        for entry in entries:
            lines.append("")
            title = entry.get("title") or entry["htmlPath"].name
            lines.append(f"対象資料: {title}")
            if entry.get("specPath"):
                lines.append(f"spec JSON: {entry['specPath']}")
            if entry.get("sourcePath"):
                lines.append(f"原文ファイル: {entry['sourcePath']}")
            for idx, ann in enumerate(entry["annotations"], 1):
                section = ann.get("section")
                sec_part = f"(セクション: {section})" if section else ""
                lines.append(
                    f"{idx}. 引用「{truncate(str(ann.get('exact', '')))}」{sec_part}"
                )
                lines.append(f"   コメント: {ann.get('comment', '')}")
                lines.append(f"   id: {ann.get('id', '')}")
        lines.append("")
        lines.append(
            "図解を更新する場合は spec JSON を編集して build_html.py を --open なしで再実行してください(開いているブラウザタブは自動で再読み込みされます)。"
        )
        lines.append(
            f"対応が完了したコメントは `python3 {resolve_script} <id> [<id> ...]` を実行して解決済みにしてください。コメントファイル(.comments.json)を直接編集しないでください。"
        )
        if out_of_scope_count > 0:
            lines.append(
                f"なお現在の作業ディレクトリ外にも未対応コメントが {out_of_scope_count} 件あります。"
            )
    for path in unreadable_paths:
        lines.append(
            f"警告: {path} を読み込めませんでした。このファイルのコメントは提示されていません。"
        )
    return "\n".join(lines)
