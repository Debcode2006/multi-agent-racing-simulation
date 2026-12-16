import math
from agents.base import BaseAgent, Action

def wrap_angle(a):
    return (a + math.pi) % (2 * math.pi) - math.pi

class RuleAgent(BaseAgent):
    name = "Rule-based"
    def act(self, obs):
        error = wrap_angle(obs["target_heading"] - obs["heading"])
        steering = max(-1, min(1, error * 1.8))
        target_speed = 140 if abs(error) < 0.65 else 90
        if obs["nearest_obstacle_distance"] < 100:
            target_speed = min(target_speed, 60)
        speed_error = target_speed - obs["speed"]
        return Action(steering,
                      max(0, min(1, speed_error / 65)),
                      max(0, min(1, -speed_error / 55)))
