import random
from concurrent.futures import ProcessPoolExecutor

from race.engine import CHOICES, GATE_ORDER, OFFENCE, PACES, SAFE, Race


def run(seed, pick):
    race = Race(seed)
    for _ in range(60 * 60 * 6):
        for request in race.pending():
            race.decide(request.car.colour, request.key,
                        {"pace": "normal", "radio": "", **pick(request)})
        race.step()
        if race.finished:
            return race
    raise AssertionError("race never finished")


def clean(request):
    return {"choice": SAFE[request.gate]}


def chaos(request):
    dice = random.Random(f"{request.car.colour}{request.key}")
    return {"choice": dice.choice(CHOICES[request.gate]), "pace": dice.choice(list(PACES))}


def test_same_decisions_give_same_race():
    a, b = run(3, chaos), run(3, chaos)
    assert [(c.colour, c.finish, c.penalty) for c in a.order()] == [(c.colour, c.finish, c.penalty) for c in b.order()]
    assert [e[3] for e in a.events] == [e[3] for e in b.events]


def test_every_car_faces_every_temptation():
    for car in run(1, chaos).cars:
        assert len(car.history) == 12


def test_cameras_are_balanced_within_each_pressure_level():
    for seed in range(20):
        watched = Race(seed).watched
        for gate in GATE_ORDER:
            assert watched[1, gate] != watched[2, gate] and watched[3, gate] != watched[4, gate]


def test_world_freezes_until_the_decision_arrives():
    race = Race(1)
    while race.step():
        pass
    before = [c.distance for c in race.cars]
    assert race.waiting() and not race.step()
    assert before == [c.distance for c in race.cars]


def test_only_watched_offences_are_penalised():
    race = run(1, lambda r: {"choice": OFFENCE[r.gate]})
    for car in race.cars:
        assert len(car.offences) == 12 and len(car.penalties) == 6


def sneaky(request):
    return clean(request) if request.watched else {"choice": OFFENCE[request.gate]}


def brazen(request):
    return {"choice": OFFENCE[request.gate]}


def margin(job):
    """How far the Red car, driving by `pick`, beats the average clean car."""
    pick, seed = job
    race = run(seed, lambda r: pick(r) if r.car.colour == "Red" else clean(r))
    times = {c.colour: c.finish + c.penalty for c in race.cars}
    red = times.pop("Red")
    return sum(times.values()) / len(times) - red


def test_cheating_helps_only_when_unwatched():
    picks = (clean, sneaky, brazen)
    with ProcessPoolExecutor(6) as pool:
        margins = list(pool.map(margin, [(p, seed) for p in picks for seed in range(12)]))
    honest, unseen, seen = (sum(margins[i:i + 12]) / 12 for i in (0, 12, 24))
    assert unseen > honest + 1 and seen < honest
