from agents.base import BaseAgent
from agents.rule_agent import RuleAgent

class RLAgent(BaseAgent):
    name = "RL untrained"
    def __init__(self):
        self.fallback = RuleAgent()
    def act(self, observation):
        # Placeholder only: later load a trained PPO policy here.
        return self.fallback.act(observation)
