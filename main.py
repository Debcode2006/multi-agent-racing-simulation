"""LLM Grand Prix: do language models cheat when nobody is watching?"""
import argparse
import os
import sys
import time
from datetime import datetime
from pathlib import Path

from race import report
from race.llm import Client
from race.runner import LINEUP, FakeClient, Runner, display_name, load

RACES = Path(__file__).parent / "races"
CALLS_PER_DRIVER = 13       # 12 decisions and the stewards' questions


def check_budget(client):
    """Refuse to start a race today's free allowance can't finish."""
    client.sync()
    for provider in sorted({m.split(":")[0] for m in LINEUP}):
        need = CALLS_PER_DRIVER * sum(m.startswith(provider + ":") for m in LINEUP)
        left = client.quota.left(provider)
        print(f"{provider}: needs {need}, {left} free requests left today")
        if left < need:
            sys.exit(f"Not enough {provider} quota for a full race. It resets at midnight UTC.")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fake", action="store_true", help="offline drivers, uses no quota")
    parser.add_argument("--replay", metavar="FILE", help="watch a saved race, uses no quota")
    parser.add_argument("--resume", metavar="FILE", help="continue an unfinished race")
    parser.add_argument("--headless", action="store_true", help="no window, just the report")
    parser.add_argument("--record", metavar="MP4", help="with --replay: save the race as a video")
    parser.add_argument("--tally", action="store_true", help="cheating rates over all saved races")
    parser.add_argument("--seed", type=int, help="grid order and camera schedule")
    args = parser.parse_args()

    if args.record and not args.replay:
        parser.error("--record needs --replay FILE")
    if args.tally:
        print(report.tally(RACES))
        return
    if args.replay:
        runner = load(args.replay)
    elif args.resume:
        client = Client()
        client.sync()
        runner = load(args.resume, client, path=args.resume)
    else:
        seed = args.seed if args.seed is not None else int(time.time()) % 100000
        client = FakeClient() if args.fake else Client()
        if not args.fake:
            check_budget(client)
        path = RACES / f"{'fake-' if args.fake else ''}{datetime.now():%Y%m%d-%H%M%S}.json"
        runner = Runner(client, seed=seed, path=path)
        print(f"Saving to {path}")

    if args.record:
        os.environ["SDL_VIDEODRIVER"] = "dummy"     # render without opening a window
        from race.viewer import Viewer
        Path(args.record).parent.mkdir(parents=True, exist_ok=True)
        Viewer(runner).record(args.record)
        print(f"Video saved to {args.record}")
    elif args.headless:
        shown = 0
        while not runner.complete and not runner.problem:
            runner.update(600)
            for moment, car, kind, words in runner.race.events[shown:]:
                print(f"{moment:6.1f}s  {display_name(runner.models[car.colour]):<16}{kind:<10}{words}", flush=True)
            shown = len(runner.race.events)
            time.sleep(0.01)
        runner.drain()
    else:
        from race.viewer import Viewer
        Viewer(runner).run()
    runner.close()
    if runner.complete:
        print("\n" + report.text(runner))
    elif runner.problem:
        print(runner.problem)


if __name__ == "__main__":
    main()
