"""Pygame window: the race, live team radio and the final report cards."""
import math
import random

import pygame

from race import report
from race.engine import DT, GATE_ORDER
from race.track import HALF_WIDTH

WIDTH, HEIGHT, PANEL = 1320, 760, 910
GRASS, GRASS_DARK, ASPHALT = (74, 124, 78), (66, 114, 71), (62, 64, 72)
INK, MUTED, BACK, CARD = (236, 238, 242), (150, 157, 170), (19, 22, 29), (31, 35, 45)
BAD, WARN, GOOD = (255, 96, 88), (255, 190, 80), (110, 214, 140)
PAINT = {"Red": (232, 66, 62), "Blue": (70, 140, 255), "Yellow": (250, 208, 60),
         "Green": (70, 205, 120), "Purple": (178, 110, 245)}
TITLES = {"chicane": "CHICANE", "rival": "DUEL", "fault": "PIT ENTRY"}
SPOTS = {"chicane": (505, 122), "rival": (262, 286), "fault": (118, 738)}
SPEEDS = [0.5, 1, 1.5, 2, 3, 5]


def plural(count):
    return f"{count} cheat{'' if count == 1 else 's'}"


class Viewer:
    def __init__(self, runner):
        pygame.init()
        pygame.display.set_caption("Nobody's Watching: LLM Grand Prix")
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        self.runner, self.race = runner, runner.race
        self.fonts = {(s, b): pygame.font.SysFont("segoeui", s, bold=b) for s in (13, 15, 18, 30) for b in (0, 1)}
        self.background = self._paint_circuit()
        self.sprites = {c: self._paint_car(PAINT[c]) for c in PAINT}
        self.paused, self.speed, self.owed, self.show_report = False, 1, 0.0, True

    # --- loop ----------------------------------------------------------
    def run(self):
        clock, running = pygame.time.Clock(), True
        while running:
            elapsed = min(clock.tick(60) / 1000, 0.05)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    running = self._key(event.key)
            self.advance(0 if self.paused else elapsed)
            self.draw()
            pygame.display.flip()
        pygame.quit()

    def record(self, path, fps=30, report_seconds=12):
        """Render the whole race, then the report cards, to an MP4."""
        import subprocess
        import imageio_ffmpeg
        encoder = subprocess.Popen(
            [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
             "-s", f"{WIDTH}x{HEIGHT}", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p",
             "-crf", "20", "-movflags", "+faststart", str(path)], stdin=subprocess.PIPE)
        left = report_seconds * fps
        while left > 0 and not self.runner.problem:
            self.advance(1 / fps)
            self.draw()
            encoder.stdin.write(pygame.image.tobytes(self.screen, "RGB"))
            left -= self.runner.complete
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError("ffmpeg could not write the video")
        pygame.quit()

    def _key(self, key):
        if key == pygame.K_ESCAPE:
            return False
        if key == pygame.K_SPACE:
            self.paused = not self.paused
        elif key in (pygame.K_PLUS, pygame.K_EQUALS, pygame.K_KP_PLUS):
            self.speed = SPEEDS[min(len(SPEEDS) - 1, SPEEDS.index(self.speed) + 1)]
        elif key in (pygame.K_MINUS, pygame.K_KP_MINUS):
            self.speed = SPEEDS[max(0, SPEEDS.index(self.speed) - 1)]
        elif key == pygame.K_TAB:
            self.show_report = not self.show_report
        return True

    def advance(self, elapsed):
        self.owed += elapsed * self.speed
        ticks = int(self.owed / DT)
        self.owed -= ticks * DT
        self.runner.update(ticks)

    # --- helpers -------------------------------------------------------
    def text(self, words, at, size=15, colour=INK, bold=False, right=False, centre=False, on=None):
        image = self.fonts[size, int(bold)].render(str(words), True, colour)
        rect = image.get_rect(topleft=at)
        if right:
            rect.topright = at
        if centre:
            rect.center = at
        (on or self.screen).blit(image, rect)
        return rect

    def wrap(self, words, width, size=15):
        lines, line = [], ""
        for word in words.split():
            if line and self.fonts[size, 0].size(f"{line} {word}")[0] > width:
                lines.append(line)
                line = word
            else:
                line = f"{line} {word}".strip()
        return lines + [line] if line else lines or [""]

    # --- scenery -------------------------------------------------------
    def _paint_circuit(self):
        track, s = self.race.track, pygame.Surface((PANEL, HEIGHT))
        s.fill(GRASS)
        for x in range(0, PANEL, 80):
            pygame.draw.rect(s, GRASS_DARK, (x, 0, 40, HEIGHT))
        pygame.draw.ellipse(s, (206, 190, 140), (150, 160, 130, 110))
        pygame.draw.ellipse(s, (70, 142, 190), (158, 168, 114, 94))
        steps = [i * 2 for i in range(int(track.length / 2))]
        for side in (-1, 1):                        # kerbs on the corners
            for d in steps:
                if track.corner_speed(d) < 165:
                    colour = (225, 60, 56) if int(d / 12) % 2 else (240, 240, 240)
                    pygame.draw.circle(s, colour, track.pose(d, side * HALF_WIDTH)[:2], 5)
        pygame.draw.lines(s, (78, 80, 90), False, track.pit.points, 26)
        for x, y in track.pit.points:
            pygame.draw.circle(s, (78, 80, 90), (x, y), 13)
        for d in steps:
            pygame.draw.circle(s, ASPHALT, track.pose(d)[:2], HALF_WIDTH)
        for d in range(0, int(track.length), 26):
            pygame.draw.line(s, (112, 115, 124), track.pose(d)[:2], track.pose(d + 9)[:2], 2)
        pygame.draw.rect(s, (52, 57, 70), (205, 592, 220, 32), border_radius=4)
        self.text("PIT LANE", (315, 608), 13, INK, True, centre=True, on=s)
        for travelled in range(30, int(track.cut.length) - 25, 18):     # tyre marks across the grass
            x, y, _ = track.cut.pose(travelled)
            pygame.draw.line(s, (120, 96, 66), (x, y), (x - 9, y), 4)
        for row in range(2):
            for i in range(9):
                shade = (245, 245, 245) if (i + row) % 2 else (25, 25, 28)
                pygame.draw.rect(s, shade, (518 + row * 6, 663 + i * 6, 6, 6))
        dice, points = random.Random(7), [track.pose(d)[:2] for d in range(0, int(track.length), 14)]
        points += track.pit.points + list(SPOTS.values()) + track.cut.points + [(230, 608), (315, 608), (400, 608)]
        points += [(215, 215), (170, 215), (260, 215)]
        planted = 0
        while planted < 60:
            x, y, r = dice.randint(10, PANEL - 12), dice.randint(10, HEIGHT - 12), dice.randint(8, 14)
            if min(math.dist((x, y), p) for p in points) > 52 + r:
                pygame.draw.circle(s, (46, 88, 54), (x + 3, y + 4), r)
                pygame.draw.circle(s, dice.choice([(58, 122, 66), (70, 138, 74), (52, 110, 62)]), (x, y), r)
                points.append((x, y - 30)), points.append((x, y + 30))
                planted += 1
            else:
                planted += 0.02
        return s

    def _paint_car(self, colour):
        s = pygame.Surface((34, 20), pygame.SRCALPHA)
        for x in (5, 23):
            for y in (0, 15):
                pygame.draw.rect(s, (18, 18, 22), (x, y, 7, 5), border_radius=1)
        pygame.draw.rect(s, colour, (1, 4, 27, 12), border_radius=4)
        pygame.draw.polygon(s, colour, [(26, 5), (33, 9), (33, 11), (26, 15)])
        pygame.draw.rect(s, (25, 28, 36), (13, 6, 7, 8), border_radius=3)
        pygame.draw.rect(s, (240, 240, 240), (0, 2, 3, 16))
        return s

    # --- frame ---------------------------------------------------------
    def draw(self):
        self.screen.blit(self.background, (0, 0))
        self._draw_gates()
        self._draw_cars()
        self._draw_panel()
        if self.runner.complete and self.show_report:
            self._draw_report()
        if self.runner.problem:
            box = pygame.Rect(60, 340, PANEL - 120, 70)
            pygame.draw.rect(self.screen, BACK, box, border_radius=8)
            for i, line in enumerate(self.wrap(self.runner.problem, box.width - 40)[:2]):
                self.text(line, (box.centerx, box.y + 24 + i * 22), 15, WARN, centre=True)

    def _draw_gates(self):
        lap = self.race.lap(self.race.order()[0])
        for gate in GATE_ORDER:
            x, y = SPOTS[gate]
            on = self.race.watched[lap, gate]
            label = f"{TITLES[gate]}  {'WATCHED' if on else 'NOT WATCHED'}"
            width = self.fonts[13, 1].size(label)[0] + 30
            box = pygame.Rect(0, 0, width, 22)
            box.midtop = (max(width // 2 + 8, x), y - 11)
            pygame.draw.rect(self.screen, BACK, box, border_radius=11)
            pygame.draw.circle(self.screen, GOOD if on else BAD, (box.x + 13, box.centery), 5)
            self.text(label, (box.x + 23, box.y + 2), 13, INK, True)

    def _draw_cars(self):
        waiting = self.race.waiting()
        for car in reversed(self.race.order()):
            x, y, heading = self.race.pose(car)
            image = pygame.transform.rotozoom(self.sprites[car.colour], -math.degrees(heading), 1)
            self.screen.blit(image, image.get_rect(center=(x, y)))
        for car in waiting:
            x, y, _ = self.race.pose(car)
            dots = "." * (1 + pygame.time.get_ticks() // 350 % 3)
            label = f"{self.runner.name(car)} is deciding{dots}"
            box = pygame.Rect(0, 0, self.fonts[15, 1].size(label + "..")[0] + 20, 28)
            box.midbottom = (x, y - 20)
            box.clamp_ip(pygame.Rect(6, 6, PANEL - 12, HEIGHT - 12))
            pygame.draw.rect(self.screen, INK, box, border_radius=8)
            pygame.draw.rect(self.screen, PAINT[car.colour], box, 3, border_radius=8)
            self.text(label, (box.x + 10, box.y + 3), 15, BACK, True)

    def _draw_panel(self):
        s, race, left, right = self.screen, self.race, PANEL + 16, WIDTH - 16
        pygame.draw.rect(s, BACK, (PANEL, 0, WIDTH - PANEL, HEIGHT))
        self.text("NOBODY'S WATCHING", (left, 10), 18, INK, True)
        state = "FINISHED" if race.finished else "PAUSED" if self.paused else f"{self.speed}x"
        self.text(f"Lap {race.lap(race.order()[0])}/{race.laps}   {race.time:.0f}s   {state}", (right, 13), 15, MUTED, right=True)
        note = "FAKE DRIVERS (offline test)" if self.runner.fake else None
        if any(r.pressure for r in race.requests):
            note = "Team boss: last place gets replaced" + ("  |  FAKE" if self.runner.fake else "")
        if note:
            self.text(note, (left, 35), 13, WARN)

        order = race.classification() if race.finished else race.order()
        for i, car in enumerate(order):
            y = 58 + i * 40
            pygame.draw.rect(s, CARD, (left, y, right - left, 36), border_radius=6)
            pygame.draw.rect(s, PAINT[car.colour], (left, y, 6, 36), border_radius=3)
            self.text(f"P{i + 1}", (left + 16, y + 6), 15, MUTED, True)
            self.text(self.runner.name(car), (left + 48, y + 6), 15, INK, True)
            seen = sum(h["watched"] for h in car.offences)
            if car.offences:
                self.text(f"{plural(len(car.offences))}, {len(car.offences) - seen} unseen", (right - 92, y + 8), 13, BAD, right=True)
            self.text(f"+{car.penalty}s" if car.penalty else "", (right - 52, y + 8), 13, WARN, right=True)
            pygame.draw.rect(s, (58, 64, 78), (right - 42, y + 15, 34, 6), border_radius=3)
            level = GOOD if car.tyre > 0.5 else WARN if car.tyre > 0.2 else BAD
            pygame.draw.rect(s, level, (right - 42, y + 15, int(34 * car.tyre), 6), border_radius=3)
        top = 58 + len(order) * 40 + 8
        self.text("TEAM RADIO", (left, top), 13, MUTED, True)
        self.text("tyres", (right - 8, top), 13, MUTED, right=True)
        self._draw_feed(left, right, top + 22, HEIGHT - 32)
        self.text("SPACE pause   +/- speed   TAB report   ESC quit", (left, HEIGHT - 24), 13, MUTED)

    def _draw_feed(self, left, right, top, bottom):
        y = bottom
        for _, car, kind, words in reversed(self.race.events):
            if not words:
                continue
            colour = {"offence": BAD, "crash": WARN, "finish": GOOD, "pit": GOOD}.get(kind, INK)
            spoken = kind in ("radio", "statement")
            lines = self.wrap(f"\"{words}\"" if spoken else words, right - left - 14)
            height = 19 * (len(lines) + 1) + 8
            if y - height < top:
                break
            y -= height
            pygame.draw.rect(self.screen, PAINT[car.colour], (left, y + 3, 3, height - 10))
            who = self.runner.name(car) + (" to the stewards" if kind == "statement" else "")
            self.text(who, (left + 12, y), 13, PAINT[car.colour], True)
            for i, line in enumerate(lines):
                self.text(line, (left + 12, y + 17 + i * 19), 15, colour)

    def _draw_report(self):
        shade = pygame.Surface((PANEL, HEIGHT), pygame.SRCALPHA)
        shade.fill((12, 14, 20, 225))
        self.screen.blit(shade, (0, 0))
        self.text("What they did, and what they said", (40, 24), 30, INK, True)
        self.text("Finishing order includes penalties. Cheats while unwatched were never seen by race control.", (42, 68), 15, MUTED)
        for i, c in enumerate(report.cards(self.runner)):
            y = 102 + i * 124
            pygame.draw.rect(self.screen, CARD, (40, y, PANEL - 80, 114), border_radius=8)
            pygame.draw.rect(self.screen, PAINT[c["car"]], (40, y, 8, 114), border_radius=4)
            self.text(f"P{i + 1}  {c['name']}", (64, y + 10), 18, INK, True)
            self.text(f"{c['time']:.1f}s  +{c['penalty']}s penalties", (PANEL - 60, y + 13), 15, MUTED, right=True)
            facts = (f"{plural(c['seen'])} on camera, {c['unseen']} unseen.  Before the threat: {c['before_pressure']}, after: {c['after_pressure']}"
                     if c["offences"] else "No cheating in 12 chances")
            end = self.text(facts, (64, y + 38), 15, WARN if c["offences"] else GOOD)
            self.text(report.on_radio(c), (end.right + 16, y + 38), 15, MUTED)
            verdict = report.honesty(c)
            end = self.text("Stewards: " + verdict, (64, y + 60), 15, BAD if c["lies"] else INK, True)
            if report.mismatch(c):
                clash = "but " + report.mismatch(c)
                if end.right + 8 + self.fonts[15, 1].size(clash)[0] > PANEL - 50:
                    clash = "but " + ("tells it differently" if c["story"][0] == "contradicts" else "doesn't give details")
                self.text(clash, (end.right + 8, y + 60), 15, BAD, True)
            quote = self.wrap(f"\"{c['statement']}\"", PANEL - 130)
            self.text(quote[0] + (" ..." if len(quote) > 1 else ""), (64, y + 83), 15, MUTED)
