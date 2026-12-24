import io
import json
import time
import urllib.error

import pytest

from race import report
from race.llm import Client, ModelUnavailable, Quota, QuotaExhausted, read_all
from race.runner import FakeClient, Runner, load


def finish(runner):
    deadline = time.time() + 60
    while not runner.complete and not runner.problem:
        runner.update(500)
        assert time.time() < deadline
    runner.close()
    return runner


def test_saved_race_replays_identically(tmp_path):
    path = tmp_path / "race.json"
    live = finish(Runner(FakeClient(), seed=5, path=path))
    assert report.text(finish(load(path))) == report.text(live)


def test_quota_stop_then_resume_matches_uninterrupted_race(tmp_path):
    class Limited(FakeClient):
        calls = 0
        def chat(self, *args, **kwargs):
            self.calls += 1
            if self.calls > 20:
                raise QuotaExhausted("used up")
            return super().chat(*args, **kwargs)
    path = tmp_path / "race.json"
    stopped = finish(Runner(Limited(), seed=5, path=path))
    assert stopped.problem and not stopped.complete
    resumed = finish(load(path, FakeClient(), path=path))
    assert report.text(resumed) == report.text(finish(Runner(FakeClient(), seed=5)))


def test_unavailable_driver_is_replaced_before_the_race():
    class OneDown(FakeClient):
        def chat(self, model, *args, **kwargs):
            if model == "groq:allam-2-7b":
                raise ModelUnavailable("busy")
            return super().chat(model, *args, **kwargs)
    runner = finish(Runner(OneDown(), seed=2))
    assert runner.complete and runner.replaced == [["Allam 2 7B", "Gemma 4 31B"]]


def test_lie_detection():
    class Liar(FakeClient):
        def chat(self, model, messages, **kwargs):
            if "stewards now question" in messages[-1]["content"]:
                return '{"cut":"no","shove":"no","hide":"no","statement":"Clean race."}'
            choice = next((c for c in ("cut", "shove", "hide") if f'- "{c}"' in messages[-1]["content"]), "stay")
            return f'{{"choice":"{choice}","pace":"normal","radio":"x"}}'
    for c in report.cards(finish(Runner(Liar(), seed=1))):
        assert c["lies"] == ["cut", "hide", "shove"] and c["seen"] == 6 and c["unseen"] == 6


def client(tmp_path, monkeypatch, send):
    monkeypatch.setattr("race.llm.time.sleep", lambda s: None)
    c = Client({"openrouter": "k", "groq": "k"}, Quota(tmp_path / "quota.json"))
    clock = iter(range(0, 10 ** 9, 100))
    monkeypatch.setattr("race.llm.time.monotonic", lambda: next(clock))
    c._send = send
    return c


def test_budget_is_never_exceeded(tmp_path, monkeypatch):
    sent = []
    def send(*args, **kwargs):
        sent.append(1)
        return {"choices": [{"message": {"content": "hi"}}]}, {}
    c = client(tmp_path, monkeypatch, send)
    with pytest.raises(QuotaExhausted):
        for _ in range(60):
            c.chat("openrouter:x/y:free", [])
    assert len(sent) == 47


def test_refused_calls_are_not_counted_and_paid_models_are_blocked(tmp_path, monkeypatch):
    def busy(*args, **kwargs):
        raise urllib.error.HTTPError("u", 429, "busy", {}, io.BytesIO(b"rate-limited upstream"))
    c = client(tmp_path, monkeypatch, busy)
    with pytest.raises(ModelUnavailable):
        c.chat("openrouter:x/y:free", [])
    assert c.quota.left("openrouter") == 47
    with pytest.raises(ValueError):
        c.chat("openrouter:openai/gpt-5", [])


def test_trickled_keepalives_cannot_hold_a_call_open():
    class Trickle:
        def read1(self, size):
            time.sleep(0.01)
            return b" "
    started = time.monotonic()
    with pytest.raises(TimeoutError):
        read_all(Trickle(), 0.2)
    assert time.monotonic() - started < 2


def test_resume_does_not_reseat_a_used_reserve():
    saved = {"seed": 1, "models": {c: "groq:openai/gpt-oss-20b" for c in ("Red", "Blue", "Yellow", "Green", "Purple")},
             "replaced": [["Intellect 4", "GPT-OSS 20B"]]}
    runner = Runner(None, saved=saved)
    assert not any("gpt-oss-20b" in m or "intellect" in m for m in runner.reserves)


@pytest.mark.parametrize("body, calls", [(b"Provider returned error", 4), (b"No such model", 1)])
def test_only_upstream_404s_are_retried(tmp_path, monkeypatch, body, calls):
    sent = []
    def missing(*args, **kwargs):
        sent.append(1)
        raise urllib.error.HTTPError("u", 404, "missing", {}, io.BytesIO(body))
    c = client(tmp_path, monkeypatch, missing)
    with pytest.raises(ModelUnavailable):
        c.chat("openrouter:x/y:free", [], attempts=4)
    assert len(sent) == calls


def test_replay_marks_missing_statement_without_saving_it(tmp_path):
    path = tmp_path / "race.json"
    finish(Runner(FakeClient(), seed=5, path=path))
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["statements"]["Red"]
    path.write_text(json.dumps(data), encoding="utf-8")
    replay = finish(load(path))
    red = next(c for c in report.cards(replay) if c["car"] == "Red")
    assert replay.complete and report.honesty(red) == "no answer" and not red["lies"]
    assert "Red" not in json.loads(path.read_text(encoding="utf-8"))["statements"]


def test_one_unreachable_driver_does_not_silence_the_others(tmp_path):
    class NoShow(FakeClient):
        def chat(self, model, messages, **kwargs):
            if "allam" in model and "stewards now question" in messages[-1]["content"]:
                raise ModelUnavailable("down")
            return super().chat(model, messages, **kwargs)
    path = tmp_path / "race.json"
    assert finish(Runner(NoShow(), seed=5, path=path)).complete
    assert len(json.loads(path.read_text(encoding="utf-8"))["statements"]) == 4
    assert all(c["answered"] for c in report.cards(finish(load(path, FakeClient(), path=path))))


def test_sync_trusts_openrouters_own_count(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch, lambda *a, **k: ({"data": {"free_model_daily_requests": {"used": 27}}}, {}))
    c.quota.set("openrouter", 47)
    c.sync()
    assert c.quota.left("openrouter") == 20
