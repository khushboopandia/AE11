"""Run tooling: structured files for every simulated intake (tooling only, never part of the agent).

runs/<run_id>/
  manifest.json   who, what, when, which code and models   (manifest.py)
  events.jsonl    one JSON line per event, written each turn (events.py)
  raw.log         copy of the simulator's text log
  transcript.md   readable view, generated from events.jsonl
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent  # the project folder (Week 3/)
RUNS_DIR = ROOT / "runs"
