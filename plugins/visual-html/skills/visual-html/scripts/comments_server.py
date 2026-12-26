#!/usr/bin/env python3
"""visual-html の HTML 配信・コメント保存・自動リロード用ローカル HTTP サーバー。"""

import datetime
import json
import mimetypes
import os
import threading
import urllib.parse
import uuid
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from comments_shared import (
    HEALTH_SERVICE_NAME,
    OUTPUT_ROOT,
    PREFERRED_PORT,
    comments_path_for_html,
    is_own_server,
    read_comments_file,
    resolve_doc_path,
    write_comments_file,
)

MAX_BODY_BYTES = 128 * 1024
MAX_TEXT_LEN = 10_000
MAX_CONTEXT_LEN = 200
MAX_META_LEN = 4096

_locks_guard = threading.Lock()
_file_locks: dict[Path, threading.Lock] = {}


def get_file_lock(path: Path) -> threading.Lock:
    key = path.resolve()
    with _locks_guard:
        lock = _file_locks.get(key)
        if lock is None:
            lock = threading.Lock()
            _file_locks[key] = lock
        return lock


def update_comments_file(path: Path, updater) -> Any:
    lock = get_file_lock(path)
    with lock:
        comments = read_comments_file(path)
        result = updater(comments)
        write_comments_file(path, comments)
        return result


class VisualHtmlServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address, handler_cls, output_root: Path):
        self.output_root = output_root.resolve()
        super().__init__(server_address, handler_cls)


class RequestHandler(BaseHTTPRequestHandler):
    server: VisualHtmlServer

    def log_message(self, format: str, *args: Any) -> None:
        # バックグラウンド常駐サーバーのため標準エラーへのアクセスログ出力は抑止する
        return

    def send_json(self, status: int, data: Any) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def read_json_body(self) -> dict[str, Any] | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None
        if length <= 0 or length > MAX_BODY_BYTES:
            return None
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) else None

    def parsed_query(self) -> tuple[str, dict[str, list[str]]]:
        parsed = urllib.parse.urlsplit(self.path)
        return parsed.path, urllib.parse.parse_qs(parsed.query)

    def doc_html_path(self, query: dict[str, list[str]]) -> Path | None:
        doc = (query.get("doc") or [""])[0]
        return resolve_doc_path(doc, self.server.output_root)

    def do_GET(self) -> None:
        path, query = self.parsed_query()
        if path == "/api/health":
            self.send_json(
                HTTPStatus.OK, {"service": HEALTH_SERVICE_NAME, "pid": os.getpid()}
            )
            return

        if path == "/api/version":
            html_path = self.doc_html_path(query)
            if html_path is None:
                self.send_json(
                    HTTPStatus.BAD_REQUEST, {"error": "doc パラメータが不正です"}
                )
                return
            try:
                st = html_path.stat()
            except OSError:
                self.send_json(
                    HTTPStatus.NOT_FOUND, {"error": "ファイルが見つかりません"}
                )
                return
            cpath = comments_path_for_html(html_path)
            try:
                cmtime = str(cpath.stat().st_mtime_ns)
            except OSError:
                cmtime = ""
            self.send_json(
                HTTPStatus.OK,
                {
                    "mtime": str(st.st_mtime_ns),
                    "size": st.st_size,
                    "commentsMtime": cmtime,
                },
            )
            return

        if path == "/api/comments":
            html_path = self.doc_html_path(query)
            if html_path is None:
                self.send_json(
                    HTTPStatus.BAD_REQUEST, {"error": "doc パラメータが不正です"}
                )
                return
            comments_path = comments_path_for_html(html_path)
            try:
                data = read_comments_file(comments_path)
            except Exception:
                self.send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": "コメントの読み込みに失敗しました"},
                )
                return
            self.send_json(HTTPStatus.OK, data)
            return

        # 静的ファイル配信(ドット始まり・ディレクトリトラバーサルは拒否)
        rel = urllib.parse.unquote(path.lstrip("/"))
        html_path = resolve_doc_path(rel, self.server.output_root)
        if html_path is None or not html_path.is_file():
            self.send_response(HTTPStatus.NOT_FOUND)
            self.end_headers()
            return
        try:
            body = html_path.read_bytes()
        except OSError:
            self.send_response(HTTPStatus.INTERNAL_SERVER_ERROR)
            self.end_headers()
            return
        ctype, _ = mimetypes.guess_type(str(html_path))
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{ctype or 'text/html'}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        path, query = self.parsed_query()
        if path != "/api/comments":
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        html_path = self.doc_html_path(query)
        if html_path is None:
            self.send_json(
                HTTPStatus.BAD_REQUEST, {"error": "doc パラメータが不正です"}
            )
            return
        body = self.read_json_body()
        if body is None:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "JSON の形式が不正です"})
            return

        exact = body.get("exact")
        prefix = body.get("prefix", "")
        suffix = body.get("suffix", "")
        comment = body.get("comment")
        section = body.get("section", "")

        if (
            not isinstance(exact, str)
            or not (1 <= len(exact) <= MAX_TEXT_LEN)
            or not isinstance(comment, str)
            or not (1 <= len(comment.strip()) <= MAX_TEXT_LEN)
            or not isinstance(prefix, str)
            or len(prefix) > MAX_CONTEXT_LEN
            or not isinstance(suffix, str)
            or len(suffix) > MAX_CONTEXT_LEN
            or not isinstance(section, str)
            or len(section) > 300
        ):
            self.send_json(
                HTTPStatus.BAD_REQUEST, {"error": "コメントの形式が不正です"}
            )
            return

        annotation = {
            "id": str(uuid.uuid4()),
            "exact": exact,
            "prefix": prefix,
            "suffix": suffix,
            "section": section,
            "comment": comment.strip(),
            "createdAt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "resolved": False,
        }
        comments_path = comments_path_for_html(html_path)
        update_comments_file(
            comments_path, lambda c: c["annotations"].append(annotation)
        )
        self.send_json(HTTPStatus.CREATED, annotation)

    def do_PUT(self) -> None:
        path, query = self.parsed_query()
        html_path = self.doc_html_path(query)
        if html_path is None:
            self.send_json(
                HTTPStatus.BAD_REQUEST, {"error": "doc パラメータが不正です"}
            )
            return
        body = self.read_json_body()
        if body is None:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "JSON の形式が不正です"})
            return
        comments_path = comments_path_for_html(html_path)

        if path == "/api/meta":

            def apply_meta(c: dict[str, Any]) -> None:
                for key in ("cwd", "specPath", "sourcePath", "title"):
                    val = body.get(key)
                    if isinstance(val, str) and 0 < len(val) <= MAX_META_LEN:
                        c[key] = val

            update_comments_file(comments_path, apply_meta)
            self.send_json(HTTPStatus.OK, {"ok": True})
            return

        if path == "/api/comments":
            cid = (query.get("id") or [""])[0]
            if not cid:
                self.send_json(
                    HTTPStatus.BAD_REQUEST, {"error": "id パラメータがありません"}
                )
                return
            new_comment = body.get("comment")
            if not isinstance(new_comment, str) or not (
                1 <= len(new_comment.strip()) <= MAX_TEXT_LEN
            ):
                self.send_json(
                    HTTPStatus.BAD_REQUEST, {"error": "コメントの形式が不正です"}
                )
                return

            def edit_one(c: dict[str, Any]) -> dict[str, Any] | None:
                for a in c["annotations"]:
                    if a.get("id") == cid:
                        a["comment"] = new_comment.strip()
                        return a
                return None

            updated = update_comments_file(comments_path, edit_one)
            if updated is None:
                self.send_json(
                    HTTPStatus.NOT_FOUND, {"error": "指定されたコメントが存在しません"}
                )
                return
            self.send_json(HTTPStatus.OK, updated)
            return

        self.send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def do_PATCH(self) -> None:
        path, query = self.parsed_query()
        if path != "/api/comments":
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        html_path = self.doc_html_path(query)
        if html_path is None:
            self.send_json(
                HTTPStatus.BAD_REQUEST, {"error": "doc パラメータが不正です"}
            )
            return
        cid = (query.get("id") or [""])[0]
        if not cid:
            self.send_json(
                HTTPStatus.BAD_REQUEST, {"error": "id パラメータがありません"}
            )
            return
        body = self.read_json_body() or {}
        resolved_flag = body.get("resolved", True)
        if not isinstance(resolved_flag, bool):
            resolved_flag = True

        comments_path = comments_path_for_html(html_path)

        def patch_one(c: dict[str, Any]) -> dict[str, Any] | None:
            for a in c["annotations"]:
                if a.get("id") == cid:
                    a["resolved"] = resolved_flag
                    return a
            return None

        target = update_comments_file(comments_path, patch_one)
        if target is None:
            self.send_json(
                HTTPStatus.NOT_FOUND, {"error": "指定されたコメントが存在しません"}
            )
            return
        self.send_json(
            HTTPStatus.OK,
            {
                "ok": True,
                "resolved": resolved_flag,
                "comment": target.get("comment", ""),
            },
        )

    def do_DELETE(self) -> None:
        path, query = self.parsed_query()
        if path != "/api/comments":
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        html_path = self.doc_html_path(query)
        if html_path is None:
            self.send_json(
                HTTPStatus.BAD_REQUEST, {"error": "doc パラメータが不正です"}
            )
            return
        cid = (query.get("id") or [""])[0]
        if not cid:
            self.send_json(
                HTTPStatus.BAD_REQUEST, {"error": "id パラメータがありません"}
            )
            return
        comments_path = comments_path_for_html(html_path)

        def delete_one(c: dict[str, Any]) -> bool:
            before = len(c["annotations"])
            c["annotations"] = [a for a in c["annotations"] if a.get("id") != cid]
            return len(c["annotations"]) != before

        removed = update_comments_file(comments_path, delete_one)
        if not removed:
            self.send_json(
                HTTPStatus.NOT_FOUND, {"error": "指定されたコメントが存在しません"}
            )
            return
        self.send_json(HTTPStatus.OK, {"ok": True})


def start_server(
    output_root: Path | None = None, preferred_port: int = PREFERRED_PORT
) -> None:
    root = (
        output_root or Path(os.environ.get("VISUAL_HTML_OUTPUT_ROOT", str(OUTPUT_ROOT)))
    ).resolve()
    root.mkdir(parents=True, exist_ok=True)
    state_path = root / ".server.json"

    try:
        server = VisualHtmlServer(("127.0.0.1", preferred_port), RequestHandler, root)
    except OSError:
        if preferred_port != 0 and is_own_server(preferred_port):
            return
        server = VisualHtmlServer(("127.0.0.1", 0), RequestHandler, root)

    port = server.server_address[1]
    write_comments_file(state_path, {"port": port, "pid": os.getpid()})
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    start_server()
