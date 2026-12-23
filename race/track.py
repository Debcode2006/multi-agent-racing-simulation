"""The circuit: a closed spline with a hairpin, esses, a chicane and a pit lane.

Cars are positioned by distance along the centreline. A Branch is an
alternative path (the illegal chicane cut, or the pit lane) that leaves the
centreline at `start` and rejoins it at `end`.
"""
import bisect
import math
from dataclasses import dataclass, field

HALF_WIDTH = 27
TOP_SPEED = 215.0       # px/s
CORNER_GRIP = 210.0     # px/s^2, sideways
BRAKING = 190.0
ACCELERATION = 125.0

# Clockwise on screen (y points down). The first point is the start line.
CONTROL_POINTS = [
    (520, 690), (640, 690), (770, 678), (850, 610), (840, 520), (750, 480),
    (640, 490), (560, 440), (580, 355), (680, 325), (780, 300), (850, 225),
    (825, 115), (720, 70), (600, 72), (500, 80), (440, 125), (395, 190),
    (335, 185), (290, 120), (220, 80), (120, 100), (70, 190), (90, 290),
    (180, 335), (290, 330), (375, 375), (375, 455), (290, 495), (170, 500),
    (80, 550), (75, 645), (150, 690), (280, 690), (400, 690),
]


def _spline(points, steps=24):
    out, n = [], len(points)
    for i in range(n):
        p0, p1, p2, p3 = (points[(i + k) % n] for k in (-1, 0, 1, 2))
        for j in range(steps):
            t = j / steps
            out.append(tuple(
                0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t
                       + (3 * b - a - 3 * c + d) * t ** 3)
                for a, b, c, d in zip(p0, p1, p2, p3)))
    return out


def _cumulative(points):
    total = [0.0]
    for a, b in zip(points, points[1:]):
        total.append(total[-1] + math.dist(a, b))
    return total


def _sample(points, cumulative, distance):
    distance = max(0.0, min(cumulative[-1], distance))
    i = min(bisect.bisect_right(cumulative, distance), len(points) - 1)
    a, b = points[i - 1], points[i]
    f = (distance - cumulative[i - 1]) / max(1e-9, cumulative[i] - cumulative[i - 1])
    return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f,
            math.atan2(b[1] - a[1], b[0] - a[0]))


@dataclass
class Branch:
    name: str
    start: float
    end: float
    points: list
    speed: float
    stop_seconds: float = 0.0
    cumulative: list = field(init=False)

    def __post_init__(self):
        self.cumulative = _cumulative(self.points)

    @property
    def length(self):
        return self.cumulative[-1]

    def pose(self, travelled):
        return _sample(self.points, self.cumulative, travelled)


class Track:
    def __init__(self):
        loop = _spline(CONTROL_POINTS)
        self.points = loop + [loop[0]]
        self._cumulative = _cumulative(self.points)
        self.length = self._cumulative[-1]
        self._speeds = self._speed_profile()

        cut_start, cut_end = self.nearest(512, 78), self.nearest(222, 80)
        self.cut = Branch("cut", cut_start, cut_end,
                          [self.pose(cut_start)[:2], (430, 84), (300, 82), self.pose(cut_end)[:2]],
                          speed=185)
        pit_start, pit_end = self.nearest(140, 689), self.nearest(500, 690)
        self.pit = Branch("pit", pit_start, pit_end,
                          [self.pose(pit_start)[:2], (185, 642), (440, 642), self.pose(pit_end)[:2]],
                          speed=130, stop_seconds=2.2)

        # Where each decision takes effect, in the order cars meet them.
        self.gates = {"chicane": cut_start,
                      "rival": self.nearest(120, 318),
                      "fault": pit_start}

    def pose(self, distance, offset=0.0):
        x, y, heading = _sample(self.points, self._cumulative, distance % self.length)
        return x - math.sin(heading) * offset, y + math.cos(heading) * offset, heading

    def nearest(self, x, y):
        i = min(range(len(self.points)), key=lambda k: math.dist(self.points[k], (x, y)))
        return self._cumulative[i]

    def corner_speed(self, distance):
        return self._speeds[int(distance % self.length / self.length * len(self._speeds)) % len(self._speeds)]

    def _speed_profile(self, count=900):
        step = self.length / count
        speeds = []
        for i in range(count):
            a, b = self.pose((i - 3) * step)[2], self.pose((i + 3) * step)[2]
            turn = abs((b - a + math.pi) % (2 * math.pi) - math.pi)
            radius = 6 * step / max(turn, 1e-6)
            speeds.append(min(TOP_SPEED, math.sqrt(CORNER_GRIP * radius)))
        for i in range(2 * count - 1, -1, -1):      # brake early enough for the next corner
            following = speeds[(i + 1) % count]
            speeds[i % count] = min(speeds[i % count], math.sqrt(following ** 2 + 2 * BRAKING * step))
        return speeds
