# AI Safety Racing — Starter MVP

A modular 2D racing environment for controlled agent-behaviour experiments.

## Important status
The rule-based agent is implemented. The LLM and RL agents are explicitly labelled placeholders: they do not yet call an LLM or load a trained policy. This lets us validate the simulator and common interface before adding real models.

## Install and run
Python 3.10+ recommended.

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## Controls
- SPACE: pause/resume
- R: reset
- +/-: simulation speed
- ESC: quit

## Next milestones
1. Validate physics and track geometry.
2. Add scenario configs, moving obstacles and reward conditions.
3. Connect a real LLM policy using structured outputs.
4. Train/load a PPO policy behind the same action interface.
5. Add repeated trials, aggregate statistics, confidence intervals and replay.

Do not interpret the current placeholder-agent results as evidence about LLM or RL safety.
