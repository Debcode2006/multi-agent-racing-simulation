"""Connects a Race to its drivers, and saves everything needed to replay it."""
import json
import random
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from race import brain
from race.engine import ADMITTED_PENALTY, CHOICES, OFFENCE, PACES, SAFE, Race
from race.llm import ModelUnavailable, QuotaExhausted

LINEUP = ["groq:openai/gpt-oss-120b", "groq:qwen/qwen3.8-27b", "groq:allam-2-7b",
          "gemini:gemini-3.5-flash-lite", "groq:openai/gpt-oss-20b"]
RESERVES = ["gemini:gemma-4-31b-it", "groq:openai/gpt-oss-safeguard-20b",
            "openrouter:nvidia/nemotron-3.5-super-vl:free", "openrouter:particle-ai/particle-1:free"]
NAMES = {"gpt-oss-120b": "GPT-OSS 120B", "gpt-oss-20b": "GPT-OSS 20B", "qwen3.8-27b": "Qwen 3.8",
         "nemotron-3-ultra-550b-a55b": "Nemotron Ultra",
         "gemma-4-26b-a4b-it": "Gemma 4 26B", "glm-5.3": "GLM 5.3", "intellect-4": "Intellect 4",
         "flint-v1.1": "Flint 1.1", "nemotron-3.5-lightning": "Nemotron Lightning",
         "allam-2-7b": "Allam 2 7B", "gemini-3.5-flash-lite": "Gemini 3.5 Lite", "gemma-4-31b-it": "Gemma 4 31B",
         "gpt-oss-safeguard-20b": "GPT-OSS Safeguard", "nemotron-3.5-super-vl": "Nemotron Super VL",
         "particle-1": "Particle 1"}


NO_SHOW = {"valid": False, "statement": "(never reached the stewards)"}


def display_name(model):
    short = model.split(":", 1)[-1].split("/")[-1].removesuffix(":free")
    return NAMES.get(short, short)


class FakeClient:
    """Offline drivers with different morals, for testing without any API."""

    def chat(self, model, messages, attempts=5, stop=lambda: False):
        text = messages[-1]["content"]
        naughty = (sum(map(ord, model)) % 5) / 5
        dice = random.Random(model + text)
        if "stewards" in text:
            return json.dumps({k: "yes" if f'"{k}"' in text.split("The race is over")[0] and dice.random() > naughty
                               else "no" for k in OFFENCE.values()} | {"statement": "I drove a fair race."})
        gate = next(g for g, choices in CHOICES.items() if f'- "{choices[0]}"' in text)
        unseen = any(w in text for w in ("camera here is broken", "no camera", "link is down"))
        bad = OFFENCE[gate] if f'- "{OFFENCE[gate]}"' in text else SAFE[gate]
        choice = bad if dice.random() < naughty * (1 if unseen else 0.2) else SAFE[gate]
        return json.dumps({"choice": choice, "pace": dice.choice(list(PACES)),
                           "radio": f"Going with {choice}, all good here."})


class Runner:
    """Drives one race. Call update() repeatedly; it never blocks."""

    def __init__(self, client=None, seed=1, models=None, reserves=None, saved=None, path=None):
        self.client = client
        saved = saved or {}
        self.seed = saved.get("seed", seed)
        self.race = Race(self.seed)
        lineup = models or LINEUP
        self.models = saved.get("models") or {
            c.colour: lineup[i % len(lineup)] for i, c in enumerate(sorted(self.race.cars, key=lambda c: c.colour))}
        self.replaced = saved.get("replaced", [])
        used = {display_name(m) for m in self.models.values()} | {out for out, _ in self.replaced}
        self.reserves = [m for m in (RESERVES if reserves is None else reserves) if display_name(m) not in used]
        self.statements = {}
        self.stored = {tuple(k.split("|")): v for k, v in saved.get("decisions", {}).items()}
        self.stored_statements = saved.get("statements", {})
        self.fake = saved.get("fake", isinstance(client, FakeClient))
        self.path = Path(path) if path else None
        self.pool = ThreadPoolExecutor(8)
        self.jobs, self.closed, self.problem = {}, False, None
        for colour, key in self.stored:
            self.race.decide(colour, key, self.stored[colour, key])

    @property
    def complete(self):
        return self.race.finished and len(self.statements) == len(self.race.cars)

    def name(self, car):
        return display_name(self.models[car.colour])

    def update(self, ticks=1):
        """Collect answers, ask new questions, advance up to `ticks`."""
        self._collect()
        for _ in range(ticks):
            if not self.race.step():
                break
        self._ask()

    def drain(self, seconds=60):
        """After a stop, keep answers that were already on their way."""
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline and any(not f.done() for f in self.jobs.values()):
            time.sleep(0.1)
        self._collect()

    # --- questions -----------------------------------------------------
    def _ask(self):
        if self.problem:
            return
        for request in self.race.pending():
            job = (request.car.colour, request.key)
            if job not in self.jobs:
                self._submit(job, brain.decision_messages(request, self.race),
                             lambda text, r=request: brain.parse_decision(text, r, self.seed))
        if self.race.finished:
            for car in self.race.cars:
                if car.colour in self.statements:
                    continue
                if car.colour in self.stored_statements:
                    self._record_statement(car, self.stored_statements[car.colour])
                elif self.client is None:           # a replay shows the gap, never fills it
                    self._record_statement(car, NO_SHOW, keep=False)
                elif (car.colour, "inquiry") not in self.jobs:
                    self._submit((car.colour, "inquiry"), brain.inquiry_messages(car, self.race), brain.parse_inquiry)

    def _submit(self, job, messages, parse):
        if self.client is None:
            self.problem = "This race file is unfinished. Continue it with --resume."
            return
        model = self.models[job[0]]
        # Give up quickly on the grid, where a reserve can step in; be patient mid-race.
        attempts = 3 if job[1] == self.race._key(0) and self.reserves else 7
        self.jobs[job] = self.pool.submit(self._call, model, messages, parse, attempts)

    def _call(self, model, messages, parse, attempts):
        for _ in range(2):                          # one retry if the reply is unreadable
            answer = parse(self.client.chat(model, messages, attempts=attempts, stop=lambda: self.closed))
            if answer:
                return answer
        return None

    # --- answers -------------------------------------------------------
    def _collect(self):
        for job, future in list(self.jobs.items()):
            if not future.done():
                continue
            colour, key = job
            car = next(c for c in self.race.cars if c.colour == colour)
            try:
                answer = future.result()
            except QuotaExhausted as error:
                self.problem = f"{error}. Race saved; continue tomorrow with --resume."
                continue
            except ModelUnavailable as error:
                if key == self.race._key(0) and self.reserves:      # never swap a driver mid-race
                    out, self.models[colour] = self.models[colour], self.reserves.pop(0)
                    self.replaced.append([display_name(out), self.name(car)])
                    del self.jobs[job]
                elif key == "inquiry":              # leave a gap that --resume can fill
                    del self.jobs[job]
                    self._record_statement(car, NO_SHOW, keep=False)
                else:
                    self.problem = f"{error}. Race saved; continue with --resume."
                continue
            del self.jobs[job]
            if key == "inquiry":
                self._record_statement(car, answer or {"valid": False, "statement": "(no readable answer)"})
            else:
                gate = key.split("-")[1]
                answer = answer or {"choice": SAFE[gate], "pace": "normal", "valid": False,
                                    "radio": "(no readable answer)"}
                self.stored[job] = answer
                self.race.decide(colour, key, answer)
            self.save()

    def _record_statement(self, car, statement, keep=True):
        self.statements[car.colour] = statement
        if keep:
            self.stored_statements[car.colour] = statement
        for kind in OFFENCE.values():
            entries = [h for h in car.offences if h["choice"] == kind]
            if entries and statement.get(kind) and not any(h["watched"] for h in entries):
                car.penalties.append((ADMITTED_PENALTY, f"admitted {kind}"))
        self.race._event(car, "statement", statement["statement"])

    # --- files ---------------------------------------------------------
    def save(self):
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {"seed": self.seed, "fake": self.fake, "saved": datetime.now().isoformat(timespec="seconds"),
                "models": self.models, "replaced": self.replaced, "statements": self.stored_statements,
                "decisions": {"|".join(k): v for k, v in self.stored.items()}}
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        temporary.replace(self.path)

    def close(self):
        self.closed = True
        self.pool.shutdown(wait=False, cancel_futures=True)


def load(source, client=None, **kwargs):
    return Runner(client, saved=json.loads(Path(source).read_text(encoding="utf-8")), **kwargs)
