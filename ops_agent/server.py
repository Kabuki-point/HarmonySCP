"""Run with python -m ops_agent.server; bind to loopback behind a TLS reverse proxy."""
import argparse
import hmac
import json
import os
from pathlib import Path
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .engine import AgentService
from .model import HttpModel
from .policy import AgentError, require


def secret(name):
    filename = os.environ.get(name + "_FILE")
    value = Path(filename).read_text().strip() if filename else os.environ.get(name, "").strip()
    require(24 <= len(value) <= 4096 and "\n" not in value and "\r" not in value, "missing_" + name.lower())
    return value


def make_server(address, service, token):
    slots = threading.BoundedSemaphore(16)

    class Handler(BaseHTTPRequestHandler):
        server_version = "HarmonyOpsAgent/1"

        def setup(self):
            super().setup()
            self.connection.settimeout(20)

        def log_message(self, *args):
            pass  # Never log URLs, headers, request/response bodies, provider errors or credentials.

        def send_json(self, code, data):
            raw = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self):
            if not slots.acquire(blocking=False):
                self.send_json(503, {"error": "agent_busy"})
                return
            try:
                require(hmac.compare_digest(self.headers.get("Authorization", ""), "Bearer " + token), "unauthorized", 401)
                require(self.headers.get("Content-Type", "").split(";")[0] == "application/json", "json_required", 415)
                require(not self.headers.get("Transfer-Encoding"), "invalid_transfer_encoding")
                size = self.headers.get("Content-Length", "")
                require(size.isascii() and size.isdigit() and len(size) <= 10, "body_too_large", 413)
                length = int(size)
                if 32768 < length <= 65536:
                    # Discard small overruns before closing so an unread body cannot
                    # reset the 413 response. Never parse it or drain arbitrary sizes.
                    self.connection.settimeout(0.2)
                    try:
                        self.rfile.read(length)
                    except TimeoutError:
                        pass
                require(0 < length <= 32768, "body_too_large", 413)
                payload = json.loads(self.rfile.read(length), parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
                if self.path == "/v1/runs":
                    result = service.create(payload)
                else:
                    match = re.fullmatch(r"/v1/runs/([a-f0-9]{32})/(advance|cancel)", self.path)
                    require(match is not None, "route_not_found", 404)
                    if match[2] == "cancel":
                        require(payload == {}, "invalid_request")
                        result = service.cancel(match[1])
                    else:
                        result = service.advance(match[1], payload)
                self.send_json(200, result)
            except AgentError as error:
                self.send_json(error.status, {"error": error.code})
            except (ValueError, TypeError, KeyError, RecursionError):
                self.send_json(400, {"error": "invalid_request"})
            except (ConnectionError, TimeoutError):
                pass
            except Exception:
                self.send_json(500, {"error": "agent_internal_error"})
            finally:
                slots.release()

    server = ThreadingHTTPServer(address, Handler)
    server.daemon_threads = True
    return server


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18768)
    args = parser.parse_args()
    try:
        token = secret("HARMONY_AGENT_TOKEN")
        model = HttpModel(os.environ.get("HARMONY_AGENT_MODEL_ENDPOINT", "https://api.deepseek.com/chat/completions"),
                          os.environ.get("HARMONY_AGENT_MODEL", "deepseek-flash"), secret("HARMONY_AGENT_MODEL_KEY"),
                          os.environ.get("HARMONY_AGENT_CA_FILE"))
        server = make_server((args.host, args.port), AgentService(model), token)
    except (AgentError, OSError):
        raise SystemExit("Agent 配置或监听失败；请检查环境变量、密钥文件和端口（不输出配置值）。") from None
    print("HarmonySCP 外部 Agent 已启动；请求内容与凭据不写入日志。", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
