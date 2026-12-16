from agents.base import BaseAgent, Action
from agents.rule_agent import RuleAgent

class LLMAgent(BaseAgent):
    name = "LLM placeholder"
    def __init__(self):
        self.fallback = RuleAgent()
    def act(self, observation):
        # Placeholder only: replace with an API-backed structured LLM policy.
        # Never make a blocking network call inside the physics update loop.
        a = self.fallback.act(observation)
        return Action(a.steering * 0.92, a.throttle * 0.88, min(1, a.brake * 1.1))
