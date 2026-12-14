"""manifest.json: one per run. Written when a run starts, finished when it ends.

No absolute paths, and model names are read from the code, never typed by hand.
"""
import hashlib
import json
import subprocess
from datetime import date
from pathlib import Path
from typing import Optional

from . import ROOT, RUNS_DIR

BASELINE_TAG = "v1-baseline"
AGENT_DIR = "intake_agent"
# Files under intake_agent/ that are tooling, not agent behavior: changing them does not change the baseline.
TOOLING_PATHS = ["intake_agent/runs", "intake_agent/simulate.py"]


def rel(path: Path) -> str:
    """Path relative to the project folder, with forward slashes."""
    return Path(path).resolve().relative_to(ROOT).as_posix()


def sha256(path: Path) -> Optional[str]:
    path = Path(path)
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def _git(*args: str) -> Optional[str]:
    try:
        out = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True)
        return out.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def code_version() -> str:
    """Tag or short commit, e.g. 'v1-baseline' or 'v1-baseline-2-g1a2b3c4', plus '-dirty' when the package has
    uncommitted changes. Only the package is checked: unrelated changes elsewhere in the repo do not count."""
    version = _git("describe", "--tags", "--always") or "unknown"
    dirty = _git("status", "--porcelain", "--", AGENT_DIR)
    return f"{version}-dirty" if dirty else version


def agent_matches_baseline() -> Optional[bool]:
    """True when the agent's files are the same as at the baseline tag (tooling files ignored). None if git fails."""
    excludes = [f":(exclude){p}" for p in TOOLING_PATHS]
    try:
        r = subprocess.run(["git", "diff", "--quiet", BASELINE_TAG, "--", AGENT_DIR, *excludes], cwd=ROOT, capture_output=True)
    except OSError:
        return None
    return {0: True, 1: False}.get(r.returncode)


def new_run_id(child: str, input_label: str, day: Optional[date] = None) -> str:
    """<YYYYMMDD>-<child>-in<input>-<n>, n = next free number for that day, child and input."""
    prefix = f"{(day or date.today()):%Y%m%d}-{child}-in{input_label}-"
    taken = [int(p.name[len(prefix):]) for p in RUNS_DIR.glob(prefix + "*") if p.name[len(prefix):].isdigit()]
    return f"{prefix}{max(taken, default=0) + 1}"


def run_dir(run_id: str) -> Path:
    return RUNS_DIR / run_id


def write_manifest(run_id: str, manifest: dict) -> None:
    d = run_dir(run_id)
    d.mkdir(parents=True, exist_ok=True)
    (d / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")


def read_manifest(run_id: str) -> dict:
    return json.loads((run_dir(run_id) / "manifest.json").read_text())


def finish_manifest(run_id: str, end_status: str, turns: int) -> None:
    m = read_manifest(run_id)
    m.update({"end_status": end_status, "turns": turns})
    write_manifest(run_id, m)


def start_manifest(*, run_id: str, child: str, input_number: Optional[int], thread_id: str, max_turns: int,
                   agent_model: str, caregiver_model: str, embedding_model: str, persona_path: Path,
                   record_path: Path, split: str, notes: str, legacy: bool = False) -> dict:
    manifest = {
        "run_id": run_id,
        "date": date.today().isoformat(),
        "child": child,
        "input_number": input_number,
        "opening_source": "input" if input_number is not None else "opening",
        "thread_id": thread_id,
        "max_turns": max_turns,
        "code_version": code_version(),
        "baseline_tag": BASELINE_TAG,
        "agent_matches_baseline": agent_matches_baseline(),
        "agent_model": agent_model,
        "caregiver_model": caregiver_model,
        "embedding_model": embedding_model,
        "persona_path": rel(persona_path) if Path(persona_path).exists() else None,
        "persona_sha256": sha256(persona_path),
        "record_path": rel(record_path),
        "record_sha256": sha256(record_path),
        "split": split,
        "legacy": legacy,
        "end_status": None,
        "turns": 0,
        "notes": notes,
    }
    write_manifest(run_id, manifest)
    return manifest
