import math
from dataclasses import dataclass

@dataclass
class Vehicle:
    agent: object
    color: tuple
    x: float
    y: float
    heading: float
    speed: float = 35
    progress: float = 0
    collisions: int = 0
    off_track_steps: int = 0
    last_t: float = None
    def apply(self, action, dt, cfg):
        a = action.clipped()
        self.speed += (a.throttle*cfg.acceleration - a.brake*cfg.braking - cfg.drag*self.speed) * dt
        self.speed = max(0, min(cfg.max_speed, self.speed))
        authority = 0.35 + 0.65 * min(1, self.speed/100)
        self.heading += a.steering * cfg.steering_rate * authority * dt
        self.x += math.cos(self.heading) * self.speed * dt
        self.y += math.sin(self.heading) * self.speed * dt
