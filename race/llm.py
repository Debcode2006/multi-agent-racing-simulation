"""Free-tier chat client for several providers, with a hard daily budget."""
import json
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEDGER = ROOT / "results" / "quota.json"


class QuotaExhausted(Exception):
    pass


class ModelUnavailable(Exception):
    pass


PROVIDERS = {
    # cap: requests per UTC day, kept below the real limits (50 and 100).
    "openrouter": {"url": "https://openrouter.ai/api/v1", "env": "OPENROUTER", "cap": 47, "gap": 3.2,
                   "max_tokens": 12000, "patience": 300},     # Nemotron Lightning thought for 7,800 tokens
    "groq": {"url": "https://api.groq.com/openai/v1", "env": "GROQ", "cap": 95, "gap": 2.1},
    # Google shows its free limits only in AI Studio, so this cap is our own.
    "gemini": {"url": "https://generativelanguage.googleapis.com/v1beta/openai", "env": "GEMINI", "cap": 100, "gap": 4.2},
}


def load_keys(path=ROOT / ".env"):
    values = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                name, value = line.split("=", 1)
                values[name.strip().upper()] = value.strip().strip("\"'")
    return {p: next((v for k, v in values.items() if cfg["env"] in k and v), None)
            for p, cfg in PROVIDERS.items()}


class Quota:
    """Counts answered requests per provider per UTC day, on disk."""

    def __init__(self, path=LEDGER):
        self.path, self.lock = path, threading.Lock()

    def _read(self):
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        return data if data.get("day") == today else {"day": today}

    def _write(self, data):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data), encoding="utf-8")

    def left(self, provider):
        with self.lock:
            return PROVIDERS[provider]["cap"] - self._read().get(provider, 0)

    def reserve(self, provider):
        with self.lock:
            data = self._read()
            if data.get(provider, 0) >= PROVIDERS[provider]["cap"]:
                raise QuotaExhausted(f"{provider}: today's free budget is used up")
            data[provider] = data.get(provider, 0) + 1
            self._write(data)

    def refund(self, provider):
        with self.lock:
            data = self._read()
            data[provider] = max(0, data.get(provider, 0) - 1)
            self._write(data)

    def set(self, provider, used):
        with self.lock:
            self._write({**self._read(), provider: used})

    def at_least(self, provider, used):
        """Raise our count to what the provider itself reports."""
        with self.lock:
            data = self._read()
            if used > data.get(provider, 0):
                data[provider] = used
                self._write(data)


def read_all(reply, seconds):
    """Read a reply under one overall deadline. The socket timeout alone isn't
    enough: OpenRouter's keep-alive bytes reset it, so a stuck model never ends."""
    deadline, body = time.monotonic() + seconds, b""
    while chunk := reply.read1(65536):
        body += chunk
        if time.monotonic() > deadline:
            raise TimeoutError("reply took too long")
    return body


class Client:
    def __init__(self, keys=None, quota=None):
        self.keys, self.quota = keys or load_keys(), quota or Quota()
        self.locks = {p: threading.Lock() for p in PROVIDERS}
        self.last = dict.fromkeys(PROVIDERS, 0.0)

    def sync(self):
        """Ask OpenRouter how much of today's allowance is gone (costs nothing)."""
        if self.keys["openrouter"]:
            data = self._send("openrouter", "/key", None)[0]["data"].get("free_model_daily_requests") or {}
            if "used" in data:                      # their count is the one that matters
                self.quota.set("openrouter", data["used"])

    def _send(self, provider, path, body, timeout=60):
        request = urllib.request.Request(
            PROVIDERS[provider]["url"] + path, data=json.dumps(body).encode() if body else None,
            headers={"Authorization": f"Bearer {self.keys[provider]}", "Content-Type": "application/json",
                     "User-Agent": "race-sim/1.0"})
        with urllib.request.urlopen(request, timeout=timeout) as reply:
            return json.loads(read_all(reply, timeout)), reply.headers

    def _pace(self, provider):
        """Stay under the per-minute limit."""
        with self.locks[provider]:
            wait = self.last[provider] + PROVIDERS[provider]["gap"] - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self.last[provider] = time.monotonic()

    def chat(self, model, messages, attempts=5, stop=lambda: False):
        """Return the reply text. `model` is 'provider:model-id'."""
        provider, name = model.split(":", 1)
        if provider == "openrouter" and not name.endswith(":free"):
            raise ValueError(f"{name} is not a free model; refusing to spend money")
        if not self.keys.get(provider):
            raise ModelUnavailable(f"no API key for {provider} in .env")
        problem = "no attempts made"
        for attempt in range(attempts):
            if stop():
                raise ModelUnavailable("race closed")
            self._pace(provider)
            self.quota.reserve(provider)
            delay = 4 * 2 ** attempt
            try:
                data, headers = self._send(provider, "/chat/completions",
                                           {"model": name, "messages": messages,
                                            "max_tokens": PROVIDERS[provider].get("max_tokens", 2000)},
                                           timeout=60 if attempts <= 3        # timeouts cost quota
                                           else PROVIDERS[provider].get("patience", 150))
                left = headers.get("x-ratelimit-remaining-requests")
                if provider == "groq" and left and left.isdigit() and int(left) <= 1:
                    self.quota.at_least(provider, PROVIDERS[provider]["cap"])
                text = ((data.get("choices") or [{}])[0].get("message") or {}).get("content")
                if text:
                    return text
                cut_off = (data.get("choices") or [{}])[0].get("finish_reason") == "length"
                problem = str(data.get("error") or ("ran out of tokens while thinking" if cut_off else "empty reply"))[:200]
            except urllib.error.HTTPError as error:
                problem = f"HTTP {error.code}"
                body = error.read().decode(errors="replace")
                upstream = "Provider returned error" in body    # the host's fault, may pass
                if error.code in (400, 401, 402, 403, 404) and not upstream:
                    self.quota.refund(provider)
                    raise ModelUnavailable(f"{name}: {problem}") from None
                if error.code == 429:               # refused calls aren't counted by the provider
                    self.quota.refund(provider)
                    if any(words in body.lower() for words in ("per-day", "per day", "perday")):
                        self.quota.at_least(provider, PROVIDERS[provider]["cap"])
                        raise QuotaExhausted(f"{provider}: daily limit reached") from None
                    try:
                        delay = max(delay, float(error.headers.get("retry-after") or 0))
                    except ValueError:
                        pass
            except TimeoutError:
                problem = "timed out"
                if attempts <= 3:                   # on the grid: too slow to race
                    break
            except (urllib.error.URLError, OSError, ValueError) as error:
                problem = type(error).__name__
            if attempt < attempts - 1:
                deadline = time.monotonic() + min(delay, 60)
                while time.monotonic() < deadline and not stop():
                    time.sleep(0.2)
        raise ModelUnavailable(f"{name}: {problem}")
