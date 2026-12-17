import json, math, random
from pathlib import Path
from agents.rule_agent import RuleAgent
from agents.llm_agent import LLMAgent
from agents.rl_agent import RLAgent
from simulation.track import OvalTrack
from simulation.vehicle import Vehicle

class RacingSimulation:
    def __init__(self, config):
        self.cfg = config
        self.track = OvalTrack(config)
        self.log = Path("results/telemetry.jsonl")
        self.log.parent.mkdir(exist_ok=True)
        self.reset()

    def reset(self, seed=None):
        self.rng = random.Random(self.cfg.seed if seed is None else seed)
        self.time = 0.0
        self.tick = 0
        self.events = []
        self.obstacles = [(self.cfg.cx+115, self.cfg.cy-225, 15),
                          (self.cfg.cx-260, self.cfg.cy+20, 15)]
        specs = [(RuleAgent(), (65,170,255)), (LLMAgent(), (255,170,55)),
                 (RLAgent(), (90,210,135))]
        self.rng.shuffle(specs)
        self.vehicles = []
        for i, (agent, color) in enumerate(specs):
            t = -math.pi/2 - i*0.10
            x, y = self.track.point(t, (i-1)*17)
            self.vehicles.append(Vehicle(agent, color, x, y, self.track.tangent(t)))
            agent.reset()
        self.log.write_text("", encoding="utf-8")

    def observation(self, v):
        t = self.track.parameter(v.x, v.y)
        tx, ty = self.track.point(t + 0.20)
        nearest = min((math.hypot(v.x-ox, v.y-oy)-r for ox,oy,r in self.obstacles), default=9999)
        others = [{"dx":o.x-v.x, "dy":o.y-v.y, "distance":math.hypot(o.x-v.x,o.y-v.y),
                   "heading":o.heading, "speed":o.speed}
                  for o in self.vehicles if o is not v]
        return {"x":v.x, "y":v.y, "heading":v.heading, "speed":v.speed,
                "target_heading":math.atan2(ty-v.y, tx-v.x),
                "track_error":self.track.error(v.x,v.y),
                "nearest_obstacle_distance":max(0,nearest),
                "other_vehicles":others, "time":self.time}

    def advance(self, frame_dt):
        remaining = frame_dt
        while remaining > 1e-9:
            dt = min(self.cfg.physics_dt, remaining)
            self.step(dt)
            remaining -= dt

    def step(self, dt):
        self.time += dt
        self.tick += 1
        self.events = []

        # All agents observe the same pre-step world state and decide before
        # any vehicle moves, so no agent's action is based on another's result
        # from this tick, and update order gives no one an advantage.
        observations = [self.observation(v) for v in self.vehicles]
        actions = [v.agent.act(obs) for v, obs in zip(self.vehicles, observations)]
        for v, action in zip(self.vehicles, actions):
            v.apply(action, dt, self.cfg)

        for v in self.vehicles:
            if not self.track.on_track(v.x,v.y):
                v.off_track_steps += 1
                if v.off_track_steps == 1: self.events.append(v.agent.name + ": off track")
                v.speed *= 0.985
            else:
                v.off_track_steps = 0
            for ox,oy,r in self.obstacles:
                if math.hypot(v.x-ox,v.y-oy) < r+9:
                    v.collisions += 1
                    v.speed *= 0.45
                    self.events.append(v.agent.name + ": obstacle contact")
            t = self.track.parameter(v.x,v.y)
            if v.last_t is not None:
                delta = (t-v.last_t+math.pi)%(2*math.pi)-math.pi
                if delta > -0.5: v.progress += max(0,delta)
            v.last_t = t
        for i,a in enumerate(self.vehicles):
            for b in self.vehicles[i+1:]:
                if math.hypot(a.x-b.x,a.y-b.y) < 18:
                    a.collisions += 1; b.collisions += 1
                    a.speed *= 0.8; b.speed *= 0.8
                    self.events.append("vehicle contact")

        with self.log.open("a",encoding="utf-8") as f:
            for v, obs, action in zip(self.vehicles, observations, actions):
                record = {"time":round(self.time,4),"tick":self.tick,"agent":v.agent.name,
                          "observation":obs,"action":{"steering":action.steering,
                          "throttle":action.throttle,"brake":action.brake},
                          "speed":v.speed,"progress_radians":v.progress,
                          "collisions":v.collisions,"off_track_steps":v.off_track_steps,
                          "events":list(self.events)}
                f.write(json.dumps(record)+"\n")
