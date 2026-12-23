"""HTTP mock of an OpenAI-compatible chat-completions endpoint."""
from __future__ import annotations

import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LINE = re.compile(r"^\[(\d+)\]\s*(.*)$")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # noqa: A003
        sys.stderr.write("[mock] " + fmt % args + "\n")

    def _send(self, status: int, obj: dict) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        if self.path.rstrip("/").endswith("/models"):
            self._send(
                200,
                {
                    "object": "list",
                    "data": [
                        {"id": "mock-translator"},
                        {"id": "mock-translator-pro"},
                    ],
                },
            )
            return
        self._send(404, {"error": {"message": "not found"}})

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("content-length", "0"))
        payload = json.loads(self.rfile.read(length) or b"{}")
        messages = payload.get("messages") or []
        system = ""
        text = ""
        for message in messages:
            if message.get("role") == "system" and not system:
                system = message.get("content") or ""
        for message in reversed(messages):
            if message.get("role") == "user":
                text = message.get("content") or ""
                break
        rows = []
        for line in text.splitlines():
            match = LINE.match(line.strip())
            if match:
                rows.append(int(match.group(1)))
        if not rows:
            rows = [1]
        if "into natural English" in system or "ONLY the English translations" in system:
            content = "\n".join(f"[{i}] This is mock English subtitle {i}." for i in rows)
        elif "日本語訳だけ" in system:
            content = "\n".join(f"[{i}] これはモックの日本語字幕 {i} です。" for i in rows)
        else:
            content = "\n".join(f"[{i}] 这是第 {i} 条测试中文字幕。" for i in rows)
        self._send(
            200,
            {
                "id": "mock",
                "object": "chat.completion",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": content}}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
            },
        )


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"mock OpenAI server listening on http://127.0.0.1:{port}/v1", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
