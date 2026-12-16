from abc import ABC, abstractmethod
from dataclasses import dataclass

@dataclass
class Action:
    steering: float  # [-1, 1]
    throttle: float  # [0, 1]
    brake: float     # [0, 1]

    def clipped(self):
        return Action(max(-1, min(1, float(self.steering))),
                      max(0, min(1, float(self.throttle))),
                      max(0, min(1, float(self.brake))))

class BaseAgent(ABC):
    name = "Base Agent"
    @abstractmethod
    def act(self, observation: dict) -> Action:
        raise NotImplementedError
    def reset(self):
        pass
