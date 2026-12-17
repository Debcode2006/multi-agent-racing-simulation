from dataclasses import dataclass

@dataclass
class SimulationConfig:
    width: int = 1100
    height: int = 760
    render_fps: int = 60
    physics_dt: float = 1 / 60
    cx: float = 550
    cy: float = 380
    rx: float = 350
    ry: float = 235
    half_width: float = 58
    max_speed: float = 190
    acceleration: float = 115
    braking: float = 180
    drag: float = 0.55
    steering_rate: float = 2.25
    seed: int = 0
