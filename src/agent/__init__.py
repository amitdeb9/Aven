"""Aven's agentic engine, modelled on the OpenClaw workflow.

    request ─▶ context (SOUL / USER / MEMORY / skills / history)
            ─▶ model picks a tool ─▶ tool runs ─▶ result goes back to the model ─▶ … ─▶ spoken answer

Pieces:
  workspace.py  plain Markdown files the agent reads and writes (persona, memory, daily log, heartbeat list)
  skills.py     SKILL.md folders that teach the agent a workflow (bundled + your own)
  tools.py      what the agent can do: Aven's built-in commands, shell, files, web, screen, memory, schedule
  loop.py       the think → act → observe loop, with step limits, confirmation and cancel
  heartbeat.py  an optional periodic check-in that follows HEARTBEAT.md
"""

from src.agent.loop import AgentLoop, AgentResult  # noqa: F401
