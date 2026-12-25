"""Protocol validation shared by the HTTP boundary and the agent loop."""
import re
import time


class AgentError(Exception):
    def __init__(self, code, status=400):
        super().__init__(code)
        self.code, self.status = code, status


def require(condition, code="invalid_request", status=400):
    if not condition:
        raise AgentError(code, status)


def text(value, limit, minimum=1):
    return isinstance(value, str) and minimum <= len(value) <= limit


def valid_service(value):
    return text(value, 136) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.@-]{0,127}\.service", value) and ".." not in value


def valid_health(value):
    if value == "":
        return True
    match = re.fullmatch(r"http://127\.0\.0\.1:([0-9]{1,5})/[A-Za-z0-9_./?=&%\-]*", value) if text(value, 256) else None
    return bool(match and 0 < int(match[1]) <= 65535)


def validate_grant(grant, now=None):
    now = time.time() * 1000 if now is None else now
    require(isinstance(grant, dict) and set(grant) == {
        "id", "connectionId", "host", "fingerprint", "service", "healthUrl", "expiresAt", "maxStarts"})
    require(text(grant["id"], 100) and re.fullmatch(r"[A-Za-z0-9_-]+", grant["id"]))
    require(type(grant["connectionId"]) is int and 0 < grant["connectionId"] <= 2147483647)
    require(text(grant["host"], 512) and text(grant["fingerprint"], 128) and grant["fingerprint"].startswith("SHA256:"))
    require(valid_service(grant["service"]) and valid_health(grant["healthUrl"]))
    require(type(grant["maxStarts"]) is int and grant["maxStarts"] == 1)
    require(type(grant["expiresAt"]) in (int, float) and now < grant["expiresAt"] <= now + 120_000,
            "authorization_expired")
    return dict(grant)


READS = ("current_metrics", "session_trend", "processes", "service_status", "recent_logs")


def validate_action(name, args, grant):
    require(isinstance(args, dict), "invalid_tool_arguments")
    if name in ("service_status", "recent_logs", "recover_service"):
        require(args == {"service": grant["service"]}, "service_outside_authorization")
    elif name == "session_trend":
        require(set(args) == {"minutes"} and type(args["minutes"]) is int and 1 <= args["minutes"] <= 60,
                "invalid_tool_arguments")
    else:
        require(name in ("current_metrics", "processes", "health_check") and not args, "tool_not_allowed")
    if name == "health_check":
        require(bool(grant["healthUrl"]), "health_not_configured")


def clean(value, limit=12000):
    """Defence in depth: phone redaction remains the primary data boundary."""
    value = re.sub(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)", "[已隐藏私钥]", value)
    value = re.sub(r"\bBearer\s+[^\s\"',;]+", "Bearer [已隐藏]", value, flags=re.I)
    value = re.sub(r"\b(?:sk-[A-Za-z0-9_-]{8,}|gh[pousr]_[A-Za-z0-9_]{12,})\b", "[已隐藏令牌]", value)
    value = re.sub(r"((?:password|passwd|pwd|passphrase|secret|token|api[_-]?key|authorization|密码|密钥|令牌)[\"']?\s*[:=]\s*)(?:\"[^\"]*\"|'[^']*'|[^\s,;&}]+)",
                   r"\1[已隐藏]", value, flags=re.I)
    value = re.sub(r"(https?://)[^\s/@]+:[^\s/@]+@", r"\1[已隐藏]@", value, flags=re.I)
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", value)[:limit]
