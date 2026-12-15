"""LLM reviewer, open coding pass: a Claude model writes plain-text notes on one run, like a human reader would.

    uv run python -m intake_agent.runs.review <run_id> [<run_id> ...]
    uv run python -m intake_agent.runs.review --all-dev           # every non-legacy dev run
    uv run python -m intake_agent.runs.review <run_id> --dry-run  # build the request, call nothing
    uv run python -m intake_agent.runs.review --all-dev --recheck-quotes  # redo the quote check only

Input per run: the reviewer prompt plus the reference pack (system), and the child's pre-intake form
(data/records/<child>.json) plus runs/<run_id>/transcript_plain.md (user message). The reviewer sees the conversation
only, never events or state, so it reads blind like the human reader.

Output per run, in error_analysis/open_coding/llm_reviewer/:
    <run_id>.md         the reviewer's notes, exactly as returned
    <run_id>.meta.json  model (requested and served), effort, prompt and input hashes, usage, and the quote check

Quote check: every quoted passage of 12+ characters in the notes is looked up in the transcript, the form and the
reference pack (after whitespace, quote-mark, underscore and asterisk normalization; a quote shortened with "..." is checked
part by part). Unmatched quotes are listed in the meta file and printed; the notes are
never changed or rejected. Existing notes are skipped unless --force is given.
"""
import argparse
import json
import re
import sys
from datetime import datetime, timezone

import anthropic
from dotenv import load_dotenv

from . import ROOT, RUNS_DIR
from .manifest import code_version, rel, sha256

MODEL = "claude-opus-5-5"
EFFORT = "high"
MAX_TOKENS = 32000
PROMPT_PATH = ROOT / "error_analysis/llm_reviewer/reviewer_prompt_v1.1.md"
PACK_PATH = ROOT / "error_analysis/llm_reviewer/reference_pack_v1.md"
RECORDS_DIR = ROOT / "data/records"
OUT_DIR = ROOT / "error_analysis/open_coding/llm_reviewer"
MIN_QUOTE = 12
# Match every quote pair in order, then drop short ones. Filtering inside the regex would pair the closing mark of a
# short quote with the opening mark of the next one and report the text between them as a quote.
QUOTE_RE = re.compile(r'"([^"\n]*)"|“([^”\n]*)”')


def system_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8").rstrip() + "\n\n" + PACK_PATH.read_text(encoding="utf-8")


def user_message(run_id: str, child: str, form: str, transcript: str) -> str:
    return (f"Run: {run_id}\nCase: {child}\n\n"
            f"<pre_intake_form>\n{form}\n</pre_intake_form>\n\n"
            f"<transcript>\n{transcript}\n</transcript>")


def _norm(text: str) -> str:
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("…", "...").replace("_", " ").replace("*", "")
    return " ".join(text.split()).lower()


def unmatched_quotes(notes: str, *sources: str) -> list[str]:
    haystack = " ".join(_norm(s) for s in sources)
    quotes = [q for a, b in QUOTE_RE.findall(notes) if len(q := a or b) >= MIN_QUOTE]
    # A quote shortened with "..." counts as found when each kept part is found.
    return [q for q in quotes
            if not all(part.strip(" .,;:") in haystack for part in _norm(q).split("...") if part.strip(" .,;:"))]


def review(client: anthropic.Anthropic | None, run_id: str, force: bool, dry_run: bool) -> None:
    run = RUNS_DIR / run_id
    manifest = json.loads((run / "manifest.json").read_text())
    child = manifest["child"]
    transcript_path, record_path = run / "transcript_plain.md", RECORDS_DIR / f"{child}.json"
    out_md, out_meta = OUT_DIR / f"{run_id}.md", OUT_DIR / f"{run_id}.meta.json"
    if out_md.exists() and not force:
        print(f"skip {run_id}: notes exist (use --force to redo)")
        return
    transcript, form = transcript_path.read_text(encoding="utf-8"), record_path.read_text(encoding="utf-8")
    system, user = system_prompt(), user_message(run_id, child, form, transcript)
    if dry_run:
        print(f"{run_id}: system {len(system):,} chars, user {len(user):,} chars, model {MODEL}, effort {EFFORT}")
        return

    with client.beta.messages.stream(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        thinking={"type": "adaptive"},
        output_config={"effort": EFFORT},
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": user}],
    ) as stream:
        response = stream.get_final_message()

    if response.stop_reason in ("refusal", "max_tokens"):
        print(f"FAILED {run_id}: stop_reason {response.stop_reason}; nothing written", file=sys.stderr)
        return
    notes = "".join(b.text for b in response.content if b.type == "text").strip() + "\n"
    missing = unmatched_quotes(notes, transcript, form, PACK_PATH.read_text(encoding="utf-8"))
    u = response.usage
    meta = {
        "run_id": run_id, "child": child, "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "model_requested": MODEL, "model_served": response.model, "effort": EFFORT, "thinking": "adaptive",
        "sampling": "model default (temperature is not accepted by this model)",
        "prompt_path": rel(PROMPT_PATH), "prompt_sha256": sha256(PROMPT_PATH),
        "reference_pack_path": rel(PACK_PATH), "reference_pack_sha256": sha256(PACK_PATH),
        "transcript_path": rel(transcript_path), "transcript_sha256": sha256(transcript_path),
        "record_path": rel(record_path), "record_sha256": sha256(record_path),
        "code_version": code_version(), "message_id": response.id, "stop_reason": response.stop_reason,
        "usage": {"input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
                  "cache_read_input_tokens": u.cache_read_input_tokens,
                  "cache_creation_input_tokens": u.cache_creation_input_tokens},
        "quotes_unmatched": missing,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)  # both files written together, so a run never has notes without meta
    out_meta.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    out_md.write_text(notes, encoding="utf-8")
    served = "" if response.model == MODEL else f" (served by {response.model})"
    print(f"wrote {rel(out_md)}{served}; unmatched quotes: {len(missing)}")
    for q in missing:
        print(f"    not found: \"{q}\"")


def recheck(run_id: str) -> None:
    """Redo the quote check on existing notes (no API call) and update the meta file."""
    out_md, out_meta = OUT_DIR / f"{run_id}.md", OUT_DIR / f"{run_id}.meta.json"
    if not (out_md.exists() and out_meta.exists()):
        print(f"skip {run_id}: no notes and meta")
        return
    meta = json.loads(out_meta.read_text())
    run = RUNS_DIR / run_id
    missing = unmatched_quotes(out_md.read_text(encoding="utf-8"), (run / "transcript_plain.md").read_text(encoding="utf-8"),
                               (RECORDS_DIR / f"{meta['child']}.json").read_text(encoding="utf-8"),
                               PACK_PATH.read_text(encoding="utf-8"))
    meta["quotes_unmatched"] = missing
    out_meta.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"{run_id}: unmatched quotes: {len(missing)}")
    for q in missing:
        print(f"    not found: \"{q}\"")


def dev_runs() -> list[str]:
    ids = []
    for p in sorted(RUNS_DIR.glob("*/manifest.json")):
        m = json.loads(p.read_text())
        if m.get("split") == "dev" and not m.get("legacy"):
            ids.append(m["run_id"])
    return ids


def main() -> int:
    parser = argparse.ArgumentParser(description="LLM reviewer: open-coding notes for runs.")
    parser.add_argument("run_ids", nargs="*")
    parser.add_argument("--all-dev", action="store_true", help="every non-legacy run in the dev split")
    parser.add_argument("--force", action="store_true", help="redo runs that already have notes")
    parser.add_argument("--recheck-quotes", action="store_true", help="redo the quote check on existing notes; no API call")
    parser.add_argument("--dry-run", action="store_true", help="build requests and report sizes; no API call")
    args = parser.parse_args()
    run_ids = dev_runs() if args.all_dev else args.run_ids
    if not run_ids:
        parser.error("give one or more run ids, or --all-dev")
    if args.recheck_quotes:
        for run_id in run_ids:
            recheck(run_id)
        return 0
    load_dotenv(ROOT / ".env")
    client = None if args.dry_run else anthropic.Anthropic()
    for run_id in run_ids:
        try:
            review(client, run_id, args.force, args.dry_run)
        except anthropic.APIError as e:  # record and move on to the next run, like batch.py
            print(f"FAILED {run_id}: {type(e).__name__}: {e}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
