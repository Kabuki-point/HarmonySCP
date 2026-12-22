"""Deterministic external service, policy, and real HTTP protocol tests. No personal keys."""
import copy
import json
from pathlib import Path
import secrets
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ops_agent.engine import AgentService
from ops_agent.model import HttpModel
from ops_agent.policy import AgentError, validate_grant
from ops_agent.server import make_server


def grant(**updates):
    return {"id": secrets.token_hex(10), "connectionId": 7, "host": "test-host", "fingerprint": "SHA256:synthetic",
            "service": "demo.service", "healthUrl": "http://127.0.0.1:8080/health", "expiresAt": time.time() * 1000 + 119000,
            "maxStarts": 1, **updates}


def tool(name, args=None):
    return {"role": "assistant", "content": "根据服务状态继续调查", "tool_calls": [{"id": "provider-call", "type": "function",
            "function": {"name": name, "arguments": json.dumps(args if args is not None else {"service": "demo.service"})}}]}


class Model:
    def __init__(self, replies=None):
        self.replies = list(replies or [tool("recent_logs"), tool("recover_service")])
        self.calls = []

    def complete(self, messages, service, timeout):
        self.calls.append(copy.deepcopy(messages))
        answer = self.replies.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def result(reply, active=False, status=200, ok=True):
    action = reply["action"]
    name = action["name"]
    target = {"target": "demo.service"} if name in ("service_status", "recent_logs", "recover_service") else {}
    return {"actionId": action["id"], "evidence": {"id": "E" + action["id"], "host": "test-host", "connectionId": 7,
            "observedAt": time.time() * 1000, "tool": name, "summary": "password=synthetic-secret" if name == "recent_logs" else "observed",
            "ok": ok, **target}, "activeState": ("active" if active else "inactive") if name == "service_status" else "",
            "httpStatus": status if name == "health_check" else 0, "recoveryState": "done" if name == "recover_service" else ""}


class AgentTests(unittest.TestCase):
    def start(self, model=None, auth=None):
        service = AgentService(model or Model())
        payload = {"grant": auth or grant(), "question": "调查服务并在授权范围内恢复"}
        return service, service.create(payload), payload

    def drive(self, service, reply, already_active=False, health=200, recovers=True):
        actions, active = [], already_active
        while reply["state"] == "tool":
            actions.append(reply["action"]["name"])
            if actions[-1] == "recover_service":
                active = recovers
            reply = service.advance(reply["runId"], result(reply, active=active, status=health))
        return reply, actions

    def test_complete_recovery_and_redaction(self):
        model = Model()
        service, reply, _ = self.start(model)
        end, actions = self.drive(service, reply)
        self.assertEqual(actions, ["current_metrics", "service_status", "recent_logs", "recover_service", "service_status", "health_check"])
        self.assertEqual(end["outcome"], "recovered")
        self.assertNotIn("synthetic-secret", json.dumps(model.calls))
        self.assertEqual(actions.count("recover_service"), 1)

    def test_active_never_starts_or_calls_model(self):
        model = Model()
        service, reply, _ = self.start(model)
        end, actions = self.drive(service, reply, already_active=True)
        self.assertEqual(end["outcome"], "already_active")
        self.assertNotIn("recover_service", actions)
        self.assertEqual(len(model.calls), 0)

    def test_health_and_service_are_separate(self):
        service, reply, _ = self.start()
        end, _ = self.drive(service, reply, health=503)
        self.assertEqual(end["outcome"], "health_failed")
        service, reply, _ = self.start(auth=grant(healthUrl=""))
        end, actions = self.drive(service, reply)
        self.assertEqual(end["outcome"], "service_active")
        self.assertNotIn("health_check", actions)

    def test_failed_start_never_retries(self):
        service, reply, _ = self.start()
        end, actions = self.drive(service, reply, recovers=False)
        self.assertEqual(end["outcome"], "not_recovered")
        self.assertEqual(actions.count("recover_service"), 1)

    def test_service_not_available_stops(self):
        service, reply, _ = self.start()
        reply = service.advance(reply["runId"], result(reply))
        end = service.advance(reply["runId"], result(reply, ok=False))
        self.assertEqual(end["outcome"], "not_executed")

    def test_model_cannot_override_no_execution(self):
        service, reply, _ = self.start(Model([{"role": "assistant", "content": "已恢复"}]))
        end, actions = self.drive(service, reply)
        self.assertEqual(end["outcome"], "not_executed")
        self.assertTrue(end["summary"].startswith("Agent 结束调查，未执行启动"))

    def test_bad_model_tools_fail_closed(self):
        cases = [tool("shell", {}), tool("recover_service", {"service": "other.service"}),
                 tool("recent_logs", {"service": "demo.service", "command": "arbitrary"}),
                 {**tool("processes", {}), "tool_calls": [tool("processes", {})["tool_calls"][0]] * 2},
                 tool("health_check", {}), AgentError("model_unavailable", 502)]
        for message in cases:
            with self.subTest(message=type(message).__name__):
                service, reply, _ = self.start(Model([message]))
                end, actions = self.drive(service, reply)
                self.assertEqual(end["outcome"], "failed")
                self.assertNotIn("recover_service", actions)

    def test_identical_retry_is_idempotent_and_conflict_rejected(self):
        service, reply, _ = self.start()
        observation = result(reply)
        next_reply = service.advance(reply["runId"], observation)
        self.assertEqual(service.advance(reply["runId"], observation), next_reply)
        altered = copy.deepcopy(observation)
        altered["evidence"]["ok"] = False
        with self.assertRaisesRegex(AgentError, "conflicting"):
            service.advance(reply["runId"], altered)

    def test_grant_cannot_create_second_run(self):
        service, _, payload = self.start()
        with self.assertRaisesRegex(AgentError, "already_used"):
            service.create(payload)

    def test_invalid_grants(self):
        for values in [{"maxStarts": 2}, {"connectionId": True}, {"service": "../demo.service"},
                       {"healthUrl": "http://169.254.169.254/"}, {"expiresAt": 0},
                       {"expiresAt": time.time() * 1000 + 130000}, {"expiresAt": float("nan")}]:
            with self.subTest(values=values), self.assertRaises(AgentError):
                validate_grant(grant(**values))

    def test_result_context_fencing(self):
        service, reply, _ = self.start()
        for key, value in [("host", "other"), ("connectionId", 8), ("tool", "shell"), ("observedAt", 1)]:
            bad = result(reply)
            bad["evidence"][key] = value
            with self.subTest(key=key), self.assertRaises(AgentError):
                service.advance(reply["runId"], bad)

    def test_cancel_and_expiry(self):
        service, reply, _ = self.start()
        service.cancel(reply["runId"])
        with self.assertRaisesRegex(AgentError, "cancelled"):
            service.advance(reply["runId"], result(reply))
        service, reply, _ = self.start()
        service.get(reply["runId"]).deadline = 0
        with self.assertRaisesRegex(AgentError, "expired"):
            service.advance(reply["runId"], result(reply))

    def test_cancel_while_model_is_running(self):
        entered, release = threading.Event(), threading.Event()

        class BlockingModel:
            def complete(self, *_):
                entered.set()
                release.wait(3)
                return tool("recover_service")

        service, reply, _ = self.start(BlockingModel())
        reply = service.advance(reply["runId"], result(reply))
        answers = []
        thread = threading.Thread(target=lambda: answers.append(service.advance(reply["runId"], result(reply))))
        thread.start()
        try:
            self.assertTrue(entered.wait(2))
            service.cancel(reply["runId"])
        finally:
            release.set()
            thread.join(3)
        self.assertEqual(answers[0]["outcome"], "failed")
        self.assertFalse(service.get(reply["runId"]).start_issued)

    def test_provider_endpoint_must_be_https_without_secrets_in_url(self):
        for endpoint in ["http://model.test/v1", "https://user:pass@model.test/v1", "https://model.test/v1?key=secret"]:
            with self.subTest(endpoint=endpoint), self.assertRaises(AgentError):
                HttpModel(endpoint, "synthetic-model", "synthetic-key")


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.token = secrets.token_urlsafe(24)
        cls.server = make_server(("127.0.0.1", 0), AgentService(Model()), cls.token)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = "http://127.0.0.1:" + str(cls.server.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(2)

    def post(self, path, data, token=None):
        request = urllib.request.Request(self.base + path, json.dumps(data).encode(),
                                         {"Content-Type": "application/json", "Authorization": "Bearer " + (token or self.token)})
        try:
            with urllib.request.urlopen(request, timeout=3) as response:
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            with error:
                return error.code, json.load(error)

    def test_real_http_full_loop(self):
        code, reply = self.post("/v1/runs", {"grant": grant(), "question": "合成服务恢复"})
        self.assertEqual(code, 200)
        active, starts = False, 0
        while reply["state"] == "tool":
            if reply["action"]["name"] == "recover_service":
                starts += 1
                active = True
            code, reply = self.post("/v1/runs/" + reply["runId"] + "/advance", result(reply, active=active))
            self.assertEqual(code, 200)
        self.assertEqual(starts, 1)
        self.assertEqual(reply["outcome"], "recovered")

    def test_http_auth_payload_route_and_cancel(self):
        self.assertEqual(self.post("/v1/runs", {}, token="wrong")[0], 401)
        self.assertEqual(self.post("/v1/runs", {"padding": "x" * 33000})[0], 413)
        self.assertEqual(self.post("/v1/missing", {})[0], 404)
        self.assertEqual(self.post("/v1/runs", {"grant": grant(), "question": "", "password": "do-not-store"})[0], 400)
        _, reply = self.post("/v1/runs", {"grant": grant(), "question": "测试取消"})
        code, cancelled = self.post("/v1/runs/" + reply["runId"] + "/cancel", {})
        self.assertEqual(code, 200)
        self.assertEqual(cancelled["state"], "cancelled")
        self.assertEqual(self.post("/v1/runs/" + reply["runId"] + "/advance", result(reply))[0], 409)


if __name__ == "__main__":
    unittest.main(verbosity=2)
