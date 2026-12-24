"""A stand-in for a hosted model: just enough of the OpenAI chat API, on localhost.

Stubbing the agents would hide what these tests are about: connections, event loops, timeouts, and
the request that really leaves the process. Nothing here needs a network or a key.
"""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

GATE = {"lane": "craft", "verdict": "answer", "decline_reason": None}
STANDALONE = {"question": "Why do you timebox retros?"}
ANSWER = {"answer": "I timebox retros.", "verdict": "answer", "sources": ["methods/setup.md"],
          "language": "en", "template_refs": []}


class ModelServer:
    """Answers every question at once. Set ``delay`` (seconds) or ``status`` to make it misbehave."""

    def __init__(self) -> None:
        self.delay = 0.0
        self.status = 200
        self.requests: list[dict] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format, *args) -> None:
                pass

            def do_POST(self) -> None:
                body = json.loads(self.rfile.read(int(self.headers["content-length"])))
                outer.requests.append(body)
                time.sleep(outer.delay)
                # An error that repeats the request, as real providers do: nothing of it may be logged.
                payload = (_completion(body) if outer.status == 200
                           else {"error": {"message": f"cannot process {body['messages']}"}})
                raw = json.dumps(payload).encode()
                try:
                    self.send_response(outer.status)
                    self.send_header("content-type", "application/json")
                    self.send_header("content-length", str(len(raw)))
                    self.send_header("retry-after-ms", "1")  # keeps the tests about errors short
                    self.end_headers()
                    self.wfile.write(raw)
                except OSError:
                    pass  # the caller gave up waiting, which is what some tests are about

        class Server(ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, request, client_address) -> None:
                pass  # a dropped connection is not news here

        self._server = Server(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_port}/v1"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()


def _reply(schema: dict) -> dict:
    """What each agent asks for is told apart by the fields it wants back."""
    fields = schema["properties"]
    return GATE if "lane" in fields else STANDALONE if "question" in fields else ANSWER


def _completion(body: dict) -> dict:
    """The reply in the shape the caller asked for: a tool call, or text that follows a JSON schema."""
    if body.get("tools"):
        function = body["tools"][0]["function"]
        reply = _reply(function["parameters"])
        message = {"role": "assistant", "content": None, "tool_calls": [
            {"id": "call-1", "type": "function",
             "function": {"name": function["name"], "arguments": json.dumps(reply)}}]}
        finish = "tool_calls"
    else:
        reply = _reply(body["response_format"]["json_schema"]["schema"])
        message, finish = {"role": "assistant", "content": json.dumps(reply)}, "stop"
    return {"id": "x", "object": "chat.completion", "created": 1, "model": body["model"],
            "choices": [{"index": 0, "finish_reason": finish, "message": message}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}
