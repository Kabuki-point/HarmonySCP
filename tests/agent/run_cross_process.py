"""Actual ArkTS controllers -> HTTP -> external Agent -> optional real model.

Native SSH is a bounded fixture here. It is NOT a Linux/systemd or device test.
"""
import argparse
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ops_agent.engine import AgentService
from ops_agent.model import HttpModel
from ops_agent.policy import AgentError
from ops_agent.server import make_server


class TestModel:
    def __init__(self):
        self.calls = 0

    def complete(self, messages, *_):
        self.calls += 1
        name = "recent_logs" if self.calls == 1 else "recover_service"
        return {"role": "assistant", "content": "检查指定服务的证据", "tool_calls": [
            {"id": "call_synthetic", "type": "function", "function": {
                "name": name, "arguments": json.dumps({"service": "demo.service"})}}]}


class BudgetModel:
    def __init__(self, model):
        self.model, self.calls = model, 0
        self.selected = []

    def complete(self, messages, service, timeout):
        if self.calls >= 6:
            raise AgentError("live_test_call_budget_exhausted")
        self.calls += 1
        answer = self.model.complete(messages, service, timeout)
        self.selected.extend(call.get("function", {}).get("name", "invalid") for call in answer.get("tool_calls", []))
        return answer


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live-key-file")
    parser.add_argument("--ca-file")
    parser.add_argument("--model", default="deepseek-flash")
    parser.add_argument("--node", default="/Applications/DevEco-Studio.app/Contents/tools/node/bin/node")
    parser.add_argument("--output")
    args = parser.parse_args()
    results = []
    scenarios = ["normal"] if args.live_key_file else ["normal", "health503", "already-active", "dropped-after-start"]
    for scenario in scenarios:
        if args.live_key_file:
            model = BudgetModel(HttpModel("https://api.deepseek.com/chat/completions", args.model,
                                Path(args.live_key_file).read_text().strip(), args.ca_file))
        else:
            model = TestModel()
        token = secrets.token_urlsafe(32)
        server = make_server(("127.0.0.1", 0), AgentService(model), token)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            environment = {**os.environ, "HARMONY_AGENT_TEST_URL": f"http://127.0.0.1:{server.server_port}/v1",
                           "HARMONY_AGENT_TEST_TOKEN": token, "HARMONY_AGENT_TEST_SCENARIO": scenario}
            print("Running external Agent HTTP composition: " + scenario + (" (real model)" if args.live_key_file else " (synthetic model)"), flush=True)
            process = subprocess.run([args.node, "tests/ops/external-agent-http.test.cjs"], env=environment,
                                      capture_output=True, text=True, timeout=130)
            # Only test diagnostics and generated fixtures are involved; never output the environment or model key.
            if process.returncode:
                print(process.stdout, end="")
                print(process.stderr, end="", file=sys.stderr)
                raise SystemExit(process.returncode)
            item = json.loads(process.stdout.strip().splitlines()[-1])
            item.update({"model": args.model if args.live_key_file else "synthetic", "modelCalls": model.calls,
                         "native": "fixture", "http": "actual-loopback"})
            if isinstance(model, BudgetModel):
                item["modelSelectedTools"] = model.selected
            results.append(item)
            print(json.dumps(item, ensure_ascii=False), flush=True)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(2)
    if args.output:
        target = Path(args.output)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
