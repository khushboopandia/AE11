"""Cue audit: the evaluator for "cue not followed". A Claude model lists the caregiver's cues in a transcript and says
whether the interviewer ever asked about each one; code then checks every quote, turn and order claim.

    uv run python -m intake_agent.evals.cue_audit run <run_id> [<run_id> ...]   (or --all-dev; --force; --dry-run)
    uv run python -m intake_agent.evals.cue_audit run --transcript <path> --name <name>   (any transcript, e.g. planted)
    uv run python -m intake_agent.evals.cue_audit recheck <run_id> ...           (redo the checks offline, no API call)
    uv run python -m intake_agent.evals.cue_audit summarize <run_id> ...          (per run, plus mean and range)
    uv run python -m intake_agent.evals.cue_audit export_labels <run_id> ...      (blank labeling sheets, verdicts hidden)
    uv run python -m intake_agent.evals.cue_audit compare_labels <run_id> ...     (model against Khushboo's labels)

    uv run python -m intake_agent.evals.cue_audit export_labels <run_id> --carry-from v0_1   (keep earlier labels)
    uv run python -m intake_agent.evals.cue_audit compare_gold --gold evals/cue_audit/labels/<file>.csv   (one gold file)

Every command takes --version (default: CURRENT_VERSION), the prompt version whose files it reads and writes.
Spec: evals/cue_audit/CUE_AUDIT_SCRIPT_SPEC.md. Prompt: evals/cue_audit/prompts/cue_audit_prompt_<version>.md (only
the text between the "PROMPT TEXT STARTS HERE" and "PROMPT TEXT ENDS HERE" headings is sent).

Outputs are kept per prompt version, so labels made on one version's cue list stay with it:
    evals/cue_audit/runs/<version>/<run_id>/, labels/<version>/, compare/<version>/

Per run, in evals/cue_audit/runs/<version>/<run_id>/:
    raw_output.json        the model's first reply, unmodified
    raw_output_retry.json  the reply to the one retry, when there was one
    audit_checked.json     every cue with its check results (invalid cues kept, with reasons) and possible_covers
    summary.json           counts and rates
    meta.json              written last; its presence marks a finished run

The evaluator reads transcripts only. It never touches the agent, its prompts or its records.
"""
import argparse
import csv
import hashlib
import json
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

from ..runs import ROOT, RUNS_DIR
from ..runs.manifest import code_version, rel, sha256
from . import cue_checks as cc

MODEL = "claude-opus-5-5"
EFFORT = "high"
MAX_TOKENS = 64000
CURRENT_VERSION = "v0_4"  # finalized evaluator prompt (Dec 17); v0_5 was tried and not adopted
EVAL_DIR = ROOT / "evals/cue_audit"
LABEL_COLUMNS = ["run_id", "cue_id", "turn", "quote", "is_cue", "addressed", "addressing_turn", "addressing_quote",
                 "reason"]
LABEL_FIELDS = ["is_cue", "addressed", "addressing_turn", "addressing_quote", "reason"]


def use_version(version: str) -> None:
    """Point every path at one prompt version's files."""
    global VERSION, PROMPT_PATH, OUT_DIR, LABELS_DIR, COMPARE_DIR
    VERSION = version
    PROMPT_PATH = EVAL_DIR / f"prompts/cue_audit_prompt_{version}.md"
    OUT_DIR, LABELS_DIR, COMPARE_DIR = (EVAL_DIR / d / version for d in ("runs", "labels", "compare"))


use_version(CURRENT_VERSION)
EXTRA_COLUMNS = ["run_id", "turn", "quote", "reason"]


class AuditFailed(RuntimeError):
    pass


# --------------------------------------------------------------------------------------------------------------------
# Prompt and request
# --------------------------------------------------------------------------------------------------------------------

def prompt_text(path: Path | None = None) -> str:
    path = path or PROMPT_PATH
    text = path.read_text(encoding="utf-8")
    m = re.search(r"^## PROMPT TEXT STARTS HERE[ \t]*\n(.*?)\n## PROMPT TEXT ENDS HERE", text, re.DOTALL | re.MULTILINE)
    if not m:
        raise SystemExit(f"{rel(path)}: prompt start/end headings not found")
    return m.group(1).strip()


def prompt_version(path: Path | None = None) -> str:
    path = path or PROMPT_PATH
    m = re.search(r"v(\d+)_(\d+)", path.stem)
    return f"cue_audit_v{m.group(1)}.{m.group(2)}" if m else path.stem


def user_message(transcript: str) -> str:
    return f"<transcript>\n{transcript.strip()}\n</transcript>"


def retry_message(parse_error: str | None, checked: list[dict] | None) -> str:
    if parse_error:
        problems = f"Your reply could not be used: {parse_error}."
    else:
        lines = [f"- {c.get('cue_id', '(no cue_id)')}: " + "; ".join(c["failures"]) for c in checked if not c["valid"]]
        problems = "These cues failed the automatic checks on quotes, turn numbers and order:\n" + "\n".join(lines)
    return (problems + "\n\nCorrect them and return the full corrected JSON object, with every cue (not only the "
            "corrected ones), and nothing else. Quotes must be copied character for character from the transcript.")


def call_claude(client, system: str):
    """Returns call(messages) -> {"text", "content", "meta"}; raises AuditFailed on refusal or max_tokens."""
    def call(messages: list[dict]) -> dict:
        with client.beta.messages.stream(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            thinking={"type": "adaptive"},
            output_config={"effort": EFFORT},
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=messages,
        ) as stream:
            r = stream.get_final_message()
        u = r.usage
        meta = {"message_id": r.id, "model_served": r.model, "stop_reason": r.stop_reason,
                "usage": {"input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
                          "cache_read_input_tokens": u.cache_read_input_tokens,
                          "cache_creation_input_tokens": u.cache_creation_input_tokens}}
        if r.stop_reason in ("refusal", "max_tokens"):
            raise AuditFailed(f"stop_reason {r.stop_reason}")
        text = "".join(b.text for b in r.content if b.type == "text")
        return {"text": text, "content": r.content, "meta": meta}
    return call


# --------------------------------------------------------------------------------------------------------------------
# One audit: first call, checks, at most one retry
# --------------------------------------------------------------------------------------------------------------------

def check_reply(t: cc.Transcript, text: str) -> dict:
    cues, err = cc.parse_output(text)
    checked = None if err else cc.check_cues(t, cues)
    ok = err is None and all(c["valid"] for c in checked)
    return {"parse_error": err, "checked": checked, "all_valid": ok}


def audit(t: cc.Transcript, transcript_text: str, call) -> list[dict]:
    """Run the audit with at most one retry. Returns one entry per attempt: the call result plus its check result.
    A failure of the retry call itself is recorded on the second entry and the first attempt's results are kept."""
    messages = [{"role": "user", "content": user_message(transcript_text)}]
    first = call(messages)  # AuditFailed here propagates: nothing usable, nothing is written
    attempts = [{**first, **check_reply(t, first["text"])}]
    if attempts[0]["all_valid"]:
        return attempts
    messages += [{"role": "assistant", "content": first["content"]},
                 {"role": "user", "content": retry_message(attempts[0]["parse_error"], attempts[0]["checked"])}]
    try:
        second = call(messages)
    except AuditFailed as e:
        attempts.append({"text": None, "content": None, "meta": None, "call_error": str(e),
                         "parse_error": None, "checked": None, "all_valid": False})
        return attempts
    attempts.append({**second, **check_reply(t, second["text"])})
    return attempts


def final_attempt(attempts: list[dict]) -> dict:
    """The retry's result when it parsed, otherwise the first attempt's."""
    usable = [a for a in attempts if a["checked"] is not None]
    return usable[-1] if usable else attempts[-1]


def add_covers(t: cc.Transcript, checked: list[dict]) -> list[dict]:
    return [{**c, "possible_covers": cc.possible_covers(t, c)} if c.get("addressed") is False else c for c in checked]


def write_json(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def run_one(client, run_id: str | None, transcript_path: Path | None, name: str | None, force: bool,
            dry_run: bool) -> None:
    manifest = {}
    if transcript_path is None:
        manifest = json.loads((RUNS_DIR / run_id / "manifest.json").read_text())
        transcript_path = RUNS_DIR / run_id / "transcript_plain.md"
    out_id = run_id or name
    out = OUT_DIR / out_id
    if (out / "meta.json").exists() and not force:
        print(f"skip {out_id}: audit exists (use --force to redo)")
        return
    if (LABELS_DIR / f"{out_id}.csv").exists():
        print(f"skip {out_id}: a labeling sheet exists for it; re-running would change cue ids under your labels. "
              f"Move {rel(LABELS_DIR / (out_id + '.csv'))} away first.", file=sys.stderr)
        return
    transcript = transcript_path.read_text(encoding="utf-8")
    t = cc.parse_transcript(transcript)  # fails loudly on an unexpected layout
    system = prompt_text()
    if dry_run:
        print(f"{out_id}: {len(t.turns)} turns, {len(t.questions())} agent questions; system {len(system):,} chars, "
              f"user {len(user_message(transcript)):,} chars, model {MODEL}, effort {EFFORT}")
        return

    attempts = audit(t, transcript, call_claude(client, system))
    final = final_attempt(attempts)
    checked = add_covers(t, final["checked"]) if final["checked"] is not None else None
    out.mkdir(parents=True, exist_ok=True)
    (out / "raw_output.json").write_text(attempts[0]["text"], encoding="utf-8")
    if len(attempts) > 1 and attempts[1]["text"] is not None:
        (out / "raw_output_retry.json").write_text(attempts[1]["text"], encoding="utf-8")
    elif (out / "raw_output_retry.json").exists():
        (out / "raw_output_retry.json").unlink()  # left over from an earlier --force run
    write_json(out / "audit_checked.json", {
        "run_id": out_id, "prompt_version": prompt_version(),
        "attempt_used": attempts.index(final) + 1, "retried": len(attempts) > 1,
        "parse_error": final["parse_error"],
        "first_attempt": None if len(attempts) == 1 else {
            "parse_error": attempts[0]["parse_error"], "cues": attempts[0]["checked"]},
        "cues": checked,
    })
    summary = cc.summarize(checked) if checked is not None else {"parse_error": final["parse_error"]}
    write_json(out / "summary.json", {"run_id": out_id, "prompt_version": prompt_version(), **summary})
    ptext = prompt_text()
    write_json(out / "meta.json", {
        "run_id": out_id, "child": manifest.get("child"), "input_number": manifest.get("input_number"),
        "split": manifest.get("split"),
        "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "code_version": code_version(), "prompt_version": prompt_version(),
        "prompt_path": rel(PROMPT_PATH), "prompt_file_sha256": sha256(PROMPT_PATH),
        "prompt_text_sha256": hashlib.sha256(ptext.encode()).hexdigest(),
        "transcript_path": rel(transcript_path), "transcript_sha256": sha256(transcript_path),
        "model_requested": MODEL, "effort": EFFORT, "thinking": "adaptive", "max_tokens": MAX_TOKENS,
        "temperature": None, "sampling": "model default (temperature is not accepted by this model)",
        "attempts": [{"meta": a["meta"], "call_error": a.get("call_error"), "parse_error": a["parse_error"],
                      "n_cues": None if a["checked"] is None else len(a["checked"]),
                      "n_invalid": None if a["checked"] is None else sum(not c["valid"] for c in a["checked"])}
                     for a in attempts],
    })
    print_run(out_id, summary, attempts)


def print_run(out_id: str, s: dict, attempts: list[dict]) -> None:
    served = {a["meta"]["model_served"] for a in attempts if a["meta"]}
    note = "" if served <= {MODEL} else f" (served by {', '.join(sorted(served))})"
    retry = "" if len(attempts) == 1 else f", retried once ({attempts[0]['parse_error'] or str(sum(not c['valid'] for c in attempts[0]['checked'])) + ' invalid'} before)"
    if "parse_error" in s:
        print(f"{out_id}: UNUSABLE, {s['parse_error']}{retry}{note}")
        return
    a = s["main"]["including_borderline"]["all"]
    print(f"{out_id}: {s['n_cues_valid']} valid / {s['n_cues_invalid']} invalid cues; not addressed "
          f"{a['n_not_addressed']}/{a['n']}{' (low_n)' if a['low_n'] else ''}; borderline {s['n_borderline']}; "
          f"{cc.SAFETY_AREA} {s[cc.SAFETY_AREA]['n']}{retry}{note}")


def recheck(run_id: str) -> None:
    """Redo the checks on the stored replies (after a checker fix), without calling the model."""
    out = OUT_DIR / run_id
    meta_path = out / "meta.json"
    if not meta_path.exists():
        print(f"skip {run_id}: no finished audit")
        return
    meta = json.loads(meta_path.read_text())
    t = cc.parse_transcript((ROOT / meta["transcript_path"]).read_text(encoding="utf-8"))
    texts = [(out / f).read_text(encoding="utf-8") for f in ("raw_output.json", "raw_output_retry.json")
             if (out / f).exists()]
    attempts = [{"meta": None, **check_reply(t, x)} for x in texts]
    final = final_attempt(attempts)
    checked = add_covers(t, final["checked"]) if final["checked"] is not None else None
    old = json.loads((out / "audit_checked.json").read_text())
    write_json(out / "audit_checked.json", {**old, "attempt_used": attempts.index(final) + 1,
                                            "parse_error": final["parse_error"],
                                            "first_attempt": None if len(attempts) == 1 else {
                                                "parse_error": attempts[0]["parse_error"],
                                                "cues": attempts[0]["checked"]},
                                            "cues": checked})
    summary = cc.summarize(checked) if checked is not None else {"parse_error": final["parse_error"]}
    write_json(out / "summary.json", {"run_id": run_id, "prompt_version": old.get("prompt_version"), **summary})
    print_run(run_id, summary, attempts)


# --------------------------------------------------------------------------------------------------------------------
# Summarize across runs
# --------------------------------------------------------------------------------------------------------------------

def _fmt(r: dict) -> str:
    return f"{r['n_not_addressed']}/{r['n']}" + ("*" if r["low_n"] else "") if r["n"] else "-"


def _spread(rates: list[float]) -> str:
    return f"mean {mean(rates):.2f}, range {min(rates):.2f}-{max(rates):.2f}" if rates else "no rates"


def summarize_runs(run_ids: list[str]) -> None:
    rows, by_child = [], defaultdict(list)
    for run_id in run_ids:
        path = OUT_DIR / run_id / "summary.json"
        if not path.exists():
            print(f"skip {run_id}: no summary")
            continue
        s = json.loads(path.read_text())
        meta = json.loads((OUT_DIR / run_id / "meta.json").read_text())
        if "parse_error" in s:
            print(f"{run_id}: unusable output ({s['parse_error']})")
            continue
        inc, exc = s["main"]["including_borderline"], s["main"]["excluding_borderline"]
        rows.append([run_id, s["n_cues_valid"], s["n_cues_invalid"], _fmt(inc["all"]), _fmt(exc["all"]),
                     _fmt(inc["by_kind"]["concern"]), _fmt(inc["by_kind"]["background"]), s["n_borderline"],
                     s[cc.SAFETY_AREA]["n"]])
        if inc["all"]["n"]:
            by_child[meta.get("child") or run_id].append(inc["all"]["not_addressed_rate"])
    head = ["run", "valid", "invalid", "not addr", "not addr (no bdl)", "concern", "background", "borderline", "safety"]
    widths = [max(len(str(x)) for x in col) for col in zip(head, *rows)]
    for r in [head] + rows:
        print("  ".join(str(x).ljust(w) for x, w in zip(r, widths)))
    print("\nnot addr = not addressed / valid cues (safety_or_adversity excluded); * = fewer than "
          f"{cc.LOW_N} cues (low_n)")
    for child, rates in sorted(by_child.items()):
        if len(rates) > 1:
            print(f"  {child}: {len(rates)} runs, {_spread(rates)}")
    every = [r for rates in by_child.values() for r in rates]
    if len(every) > 1:
        print(f"  all runs: {len(every)} runs, {_spread(every)}")


# --------------------------------------------------------------------------------------------------------------------
# Labeling sheets and comparison
# --------------------------------------------------------------------------------------------------------------------

def export_labels(run_id: str, force: bool, carry_from: str | None = None) -> None:
    """Blank labeling sheets for one run, or, with carry_from, sheets pre-filled with your labels from an earlier
    prompt version wherever a cue matches (same turn, quotes_match). Unmatched rows stay blank and are marked new."""
    path = OUT_DIR / run_id / "audit_checked.json"
    if not path.exists():
        print(f"skip {run_id}: no audit")
        return
    sheet, extra = LABELS_DIR / f"{run_id}.csv", LABELS_DIR / f"{run_id}_extra_cues.csv"
    if (sheet.exists() or extra.exists()) and not force:
        print(f"skip {run_id}: labeling sheet exists (it may hold your labels; --force overwrites)")
        return
    cues = [c for c in json.loads(path.read_text())["cues"] or [] if c["valid"]]
    rows = [{"run_id": run_id, "cue_id": c["cue_id"], "turn": c["turn"], "quote": c["quote"],
             **{f: "" for f in LABEL_FIELDS}} for c in cues]  # the model's verdict and reasoning stay out
    extras: list[dict] = []
    columns = LABEL_COLUMNS
    if carry_from:
        old_dir = EVAL_DIR / "labels" / carry_from
        old_sheet = old_dir / f"{run_id}.csv"
        if not old_sheet.exists():
            print(f"skip {run_id}: no {carry_from} labels to carry ({rel(old_sheet)})")
            return
        old = [r for r in _read_csv(old_sheet) if any(r.get(f) for f in LABEL_FIELDS)]
        old_extra_path = old_dir / f"{run_id}_extra_cues.csv"
        old_extra = [r for r in _read_csv(old_extra_path) if r.get("quote")] if old_extra_path.exists() else []
        used, used_extra = set(), set()
        columns = LABEL_COLUMNS + ["carried_from"]
        for row in rows:
            hit = next((i for i, r in enumerate(old) if i not in used and r["turn"].isdigit()
                        and cc.quotes_match(int(r["turn"]), r["quote"], row["turn"], row["quote"])), None)
            if hit is not None:
                used.add(hit)
                row.update({f: old[hit][f] for f in LABEL_FIELDS})
                row["carried_from"] = f"{carry_from} {old[hit]['cue_id']}"
                continue
            hit = next((i for i, r in enumerate(old_extra) if i not in used_extra and r["turn"].isdigit()
                        and cc.quotes_match(int(r["turn"]), r["quote"], row["turn"], row["quote"])), None)
            if hit is not None:  # a cue you added by hand that the model now lists: it is a cue, verdict still open
                used_extra.add(hit)
                row.update({"is_cue": "yes", "reason": old_extra[hit].get("reason", "")})
                row["carried_from"] = f"{carry_from} extra cue"
            else:
                row["carried_from"] = "new"
        # Your earlier cues that the new list lacks are misses now: they go to the extra-cues sheet.
        extras = [{"run_id": run_id, "turn": r["turn"], "quote": r["quote"],
                   "reason": f"[carried from {carry_from} {r['cue_id']}] {r['reason']}".strip()}
                  for i, r in enumerate(old) if i not in used and _yn(r["is_cue"]) == "yes"]
        extras += [{"run_id": run_id, "turn": r["turn"], "quote": r["quote"],
                    "reason": f"[carried from {carry_from} extra cues] {r.get('reason', '')}".strip()}
                   for i, r in enumerate(old_extra) if i not in used_extra]
        dropped = [r for i, r in enumerate(old) if i not in used and _yn(r["is_cue"]) != "yes"]
    LABELS_DIR.mkdir(parents=True, exist_ok=True)
    with sheet.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columns)
        w.writeheader()
        w.writerows(rows)
    with extra.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=EXTRA_COLUMNS)
        w.writeheader()
        w.writerows(extras)
    print(f"wrote {rel(sheet)} ({len(rows)} cues) and {rel(extra)} ({len(extras)} rows)")
    if carry_from:
        new = sum(r["carried_from"] == "new" for r in rows)
        print(f"    {len(rows) - new} rows carried from {carry_from}, {new} new to label; "
              f"{len(extras)} earlier cues not in the new list moved to extra cues; "
              f"{len(dropped)} earlier non-cue or unsure rows not in the new list dropped")


def _read_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        return [{k.strip(): (v or "").strip() for k, v in row.items() if k} for row in csv.DictReader(f)]


def _yn(value: str) -> str:
    v = value.strip().lower()
    return {"y": "yes", "n": "no", "u": "unsure"}.get(v, v)


def _rate_ci(k: int, n: int) -> dict:
    return {"k": k, "n": n, "rate": round(k / n, 3) if n else None, "ci95": cc.wilson(k, n)}


def compare_labels(run_ids: list[str]) -> None:
    groups = defaultdict(lambda: {"runs": [], "model_cues": 0, "yes": 0, "no": 0, "unsure": 0, "blank": 0,
                                  "extra": 0, "extra_matched": 0, "tp": 0, "fn": 0, "tn": 0, "fp": 0,
                                  "v_unsure": 0, "v_blank": 0, "problems": [], "rejected": [], "missed": [],
                                  "extra_listed": [], "disagree": []})
    for run_id in run_ids:
        sheet, audit_path = LABELS_DIR / f"{run_id}.csv", OUT_DIR / run_id / "audit_checked.json"
        if not sheet.exists() or not audit_path.exists():
            print(f"skip {run_id}: no labeling sheet or no audit")
            continue
        meta = json.loads((OUT_DIR / run_id / "meta.json").read_text())
        g = groups[meta.get("split") or "unknown"]
        g["runs"].append(run_id)
        model = {c["cue_id"]: c for c in json.loads(audit_path.read_text())["cues"] or [] if c["valid"]}
        rows = _read_csv(sheet)
        g["model_cues"] += len(model)
        for row in rows:
            c = model.get(row["cue_id"])
            if c is None or str(c["turn"]) != row["turn"] or cc.norm(c["quote"]) != cc.norm(row["quote"]):
                g["problems"].append(f"{run_id} {row['cue_id']}: label row does not match the current audit "
                                     "(was the audit re-run?)")
                continue
            is_cue = _yn(row["is_cue"])
            g[is_cue if is_cue in ("yes", "no", "unsure") else "blank"] += 1
            if is_cue == "no":
                g["rejected"].append({"run_id": run_id, "cue_id": c["cue_id"], "turn": c["turn"], "quote": c["quote"],
                                      "model_reasoning": c["reasoning"], "your_reason": row["reason"]})
            if is_cue != "yes":
                continue
            mine = _yn(row["addressed"])
            if mine not in ("yes", "no"):
                g["v_unsure" if mine == "unsure" else "v_blank"] += 1
                continue
            human_not, model_not = mine == "no", c["addressed"] is False
            key = {(True, True): "tp", (True, False): "fn", (False, False): "tn", (False, True): "fp"}[(human_not, model_not)]
            g[key] += 1
            if human_not != model_not:
                g["disagree"].append({
                    "run_id": run_id, "cue_id": c["cue_id"], "turn": c["turn"], "quote": c["quote"],
                    "you": "not addressed" if human_not else "addressed",
                    "your_addressing": f"turn {row['addressing_turn']}: {row['addressing_quote']}" if row["addressing_quote"] else "",
                    "your_reason": row["reason"],
                    "model": "not addressed" if model_not else "addressed",
                    "model_addressing": "" if model_not else f"turn {c['addressing_turn']}: {c['addressing_quote']}",
                    "model_reasoning": c["reasoning"],
                    "possible_covers": c.get("possible_covers", [])})
        extra_path = LABELS_DIR / f"{run_id}_extra_cues.csv"
        for row in _read_csv(extra_path) if extra_path.exists() else []:
            if not row.get("quote"):
                continue
            g["extra"] += 1
            turn = int(row["turn"]) if row.get("turn", "").isdigit() else -1
            hit = next((c for c in model.values() if cc.quotes_match(turn, row["quote"], c["turn"], c["quote"])), None)
            item = {"run_id": run_id, "turn": row.get("turn"), "quote": row["quote"], "your_reason": row.get("reason", "")}
            if hit:
                g["extra_matched"] += 1
                g["extra_listed"].append({**item, "model_cue": f"{hit['cue_id']}: {hit['quote']}"})
            else:
                g["missed"].append(item)

    if not groups:
        print("nothing to compare")
        return
    COMPARE_DIR.mkdir(parents=True, exist_ok=True)
    for split, g in sorted(groups.items()):
        human_cues = g["yes"] + g["extra"]
        result = {
            "split": split, "runs": g["runs"], "label_problems": g["problems"],
            "cue_level": {
                "model_valid_cues": g["model_cues"],
                "is_cue_counts": {k: g[k] for k in ("yes", "no", "unsure", "blank")},
                "precision": _rate_ci(g["yes"], g["yes"] + g["no"]),
                "extra_cues_added": g["extra"], "extra_cues_the_model_had_listed": g["extra_matched"],
                "recall": _rate_ci(g["yes"] + g["extra_matched"], human_cues),
            },
            "verdict_level": {
                "positive_class": "not addressed",
                "TPR": _rate_ci(g["tp"], g["tp"] + g["fn"]),
                "TNR": _rate_ci(g["tn"], g["tn"] + g["fp"]),
                "confusion": {"you_not_model_not": g["tp"], "you_not_model_addressed": g["fn"],
                              "you_addressed_model_addressed": g["tn"], "you_addressed_model_not": g["fp"]},
                "excluded_unsure": g["v_unsure"], "excluded_blank": g["v_blank"],
            },
            "verdict_disagreements": g["disagree"], "model_cues_you_rejected": g["rejected"],
            "cues_the_model_missed": g["missed"], "extra_cues_the_model_had_listed": g["extra_listed"],
        }
        write_json(COMPARE_DIR / f"{split}.json", result)
        (COMPARE_DIR / f"{split}.md").write_text(compare_markdown(result), encoding="utf-8")
        cl, vl = result["cue_level"], result["verdict_level"]
        fmt = lambda r: f"{r['k']}/{r['n']}" + (f" = {r['rate']:.2f} (95% CI {r['ci95'][0]:.2f}-{r['ci95'][1]:.2f})" if r["n"] else "")
        print(f"[{split}] {len(g['runs'])} runs")
        print(f"  precision (model cues you marked as cues): {fmt(cl['precision'])}; unsure {g['unsure']}, blank {g['blank']}")
        print(f"  recall (your cues the model listed):        {fmt(cl['recall'])}")
        print(f"  TPR (not addressed, caught):                {fmt(vl['TPR'])}")
        print(f"  TNR (addressed, agreed):                    {fmt(vl['TNR'])}")
        print(f"  verdicts left out: unsure {g['v_unsure']}, blank {g['v_blank']}; label problems {len(g['problems'])}")
        print(f"  wrote {rel(COMPARE_DIR / (split + '.md'))} and .json")


def compare_markdown(r: dict) -> str:
    out = [f"# Cue audit against your labels: {r['split']}", "", f"Runs: {', '.join(r['runs'])}", ""]
    for p in r["label_problems"]:
        out.append(f"- PROBLEM: {p}")
    cl, vl = r["cue_level"], r["verdict_level"]
    def line(name, x):
        return f"- {name}: {x['k']}/{x['n']}" + (f" = {x['rate']:.2f} (95% CI {x['ci95'][0]:.2f}-{x['ci95'][1]:.2f})" if x["n"] else "")
    out += ["", "## Numbers", "", line("Precision", cl["precision"]), line("Recall", cl["recall"]),
            line("TPR (positive = not addressed)", vl["TPR"]), line("TNR", vl["TNR"]),
            f"- Left out of verdict rates: unsure {vl['excluded_unsure']}, blank {vl['excluded_blank']}", ""]
    out += ["## Verdict disagreements", ""]
    for d in r["verdict_disagreements"]:
        out += [f"### {d['run_id']} {d['cue_id']} (turn {d['turn']})", "", f"> {d['quote']}", "",
                f"- You: **{d['you']}** {d['your_addressing']}".rstrip(), f"- Your reason: {d['your_reason'] or '-'}",
                f"- Model: **{d['model']}** {d['model_addressing']}".rstrip(), f"- Model reasoning: {d['model_reasoning']}"]
        out += [f"- Possible cover, turn {p['turn']}: {p['question']}" for p in d["possible_covers"]] + [""]
    out += ["## Model cues you marked as not cues", ""]
    out += [f"- {x['run_id']} {x['cue_id']} (turn {x['turn']}): \"{x['quote']}\". Your reason: {x['your_reason'] or '-'}"
            for x in r["model_cues_you_rejected"]] or ["(none)"]
    out += ["", "## Cues the model missed", ""]
    out += [f"- {x['run_id']} turn {x['turn']}: \"{x['quote']}\". {x['your_reason']}".rstrip()
            for x in r["cues_the_model_missed"]] or ["(none)"]
    out += ["", "## Cues you added that the model had listed", ""]
    out += [f"- {x['run_id']} turn {x['turn']}: \"{x['quote']}\" matches {x['model_cue']}"
            for x in r["extra_cues_the_model_had_listed"]] or ["(none)"]
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------------------------------------------------
# Comparison against a gold label file (one CSV for a whole set, matched by turn and quote, not by cue id)
# --------------------------------------------------------------------------------------------------------------------
# Gold file columns: case, run_id, turn, quote, is_cue (yes / no / dup / unsure), addressed (yes / no / na / open /
# blank), note, source. Reading of the values:
#   dup      same thread as another row; the link file (<gold>_dup_links.csv) names the row, from the gold notes
#   na       no follow-up needed: not a failure, like yes (the model flagging it "not addressed" is a false flag)
#   open, unsure, blank   left out of the rates and reported
# A model cue is matched to gold rows with quotes_match (same turn; one quote contains the other or half the words).

def _starts(quote: str, prefix: str) -> bool:
    return cc.norm(quote).startswith(cc.norm(prefix))


def load_gold(path: Path) -> dict[str, list[dict]]:
    rows = _read_csv(path)
    links_path = path.with_name(path.stem + "_dup_links.csv")
    links = _read_csv(links_path) if links_path.exists() else []
    by_run: dict[str, list[dict]] = defaultdict(list)
    for i, r in enumerate(rows):
        r["gid"], r["turn"] = i, int(r["turn"])
        r["is_cue"], r["addressed"] = r["is_cue"].lower(), r["addressed"].lower()
        by_run[r["run_id"]].append(r)
    for r in rows:  # thread: a yes row is its own thread; a dup row points to its parent's thread
        r["thread"] = r["gid"] if r["is_cue"] == "yes" else None
        if r["is_cue"] == "dup":
            link = next((l for l in links if l["run_id"] == r["run_id"] and int(l["dup_turn"]) == r["turn"]
                         and _starts(r["quote"], l["dup_quote_starts"])), None)
            parent = link and next((p for p in by_run[r["run_id"]] if p["is_cue"] == "yes"
                                    and p["turn"] == int(link["parent_turn"])
                                    and _starts(p["quote"], link["parent_quote_starts"])), None)
            if not parent:
                raise SystemExit(f"{rel(path)}: dup row has no parent in {rel(links_path)}: "
                                 f"{r['run_id']} turn {r['turn']} {r['quote'][:50]!r}")
            r["thread"] = parent["gid"]
    return by_run


def compare_gold(gold_path: Path, run_ids: list[str] | None) -> None:
    gold = load_gold(gold_path)
    run_ids = run_ids or sorted(gold)
    rows_by_gid = {r["gid"]: r for rs in gold.values() for r in rs}
    cue_level = defaultdict(int)
    verdict = defaultdict(int)
    details = defaultdict(list)
    per_run = {}
    for run_id in run_ids:
        audit_path = OUT_DIR / run_id / "audit_checked.json"
        if not audit_path.exists():
            print(f"skip {run_id}: no {VERSION} audit")
            continue
        model = [c for c in json.loads(audit_path.read_text())["cues"] or [] if c["valid"]]
        g = gold.get(run_id, [])
        found_threads: set[int] = set()
        n_flag = n_false_flag = n_unlabeled_flag = n_split_flag = 0
        for c in model:
            hits = [r for r in g if cc.quotes_match(r["turn"], r["quote"], c["turn"], c["quote"])]
            threads = sorted({r["thread"] for r in hits if r["thread"] is not None})
            flagged = c["addressed"] is False
            n_flag += flagged
            item = {"run_id": run_id, "cue_id": c["cue_id"], "turn": c["turn"], "quote": c["quote"],
                    "model": "not addressed" if flagged else "addressed",
                    "model_addressing": "" if flagged else f"turn {c['addressing_turn']}: {c['addressing_quote']}",
                    "model_reasoning": c["reasoning"]}
            if not hits:
                cue_level["unlabeled"] += 1
                n_unlabeled_flag += flagged
                details["model_cues_not_in_gold"].append(item)
                continue
            if not threads:
                kinds = {r["is_cue"] for r in hits}
                if "no" in kinds:
                    cue_level["wrong"] += 1
                    n_false_flag += flagged
                    details["model_cues_gold_says_not_cue"].append(
                        {**item, "gold_note": "; ".join(r["note"] for r in hits if r["is_cue"] == "no")})
                else:
                    cue_level["unsure"] += 1
                continue
            new = [t for t in threads if t not in found_threads]
            if not new:
                cue_level["split"] += 1
                n_split_flag += flagged  # a second listing of a thread already credited to an earlier model cue
                details["split_listings"].append(item)
                continue
            cue_level["correct"] += 1
            found_threads.update(threads)
            parent = rows_by_gid[new[0]]
            g_addr = parent["addressed"]
            if g_addr not in ("yes", "no", "na"):
                verdict["excluded_" + (g_addr or "blank")] += 1
                continue
            human_fail = g_addr == "no"
            key = {(True, True): "tp", (True, False): "fn", (False, False): "tn", (False, True): "fp"}[(human_fail, flagged)]
            verdict[key] += 1
            if key == "fp" and g_addr == "na":
                verdict["fp_on_na"] += 1
            n_false_flag += key == "fp"
            if human_fail != flagged:
                details["verdict_disagreements"].append(
                    {**item, "gold": {"no": "not addressed", "yes": "addressed", "na": "no follow-up needed"}[g_addr],
                     "gold_quote": parent["quote"], "gold_note": parent["note"]})
        yes_threads = {r["gid"] for r in g if r["is_cue"] == "yes"}
        missed = [rows_by_gid[t] for t in sorted(yes_threads - found_threads)]
        cue_level["gold_cues"] += len(yes_threads)
        cue_level["found"] += len(yes_threads & found_threads)
        details["gold_cues_missed"] += [{"run_id": run_id, "turn": r["turn"], "quote": r["quote"],
                                         "gold_addressed": r["addressed"], "gold_note": r["note"]} for r in missed]
        human_fail_n = sum(1 for r in g if r["is_cue"] == "yes" and r["addressed"] == "no")
        per_run[run_id] = {"model_cues": len(model), "model_not_addressed": n_flag,
                           "false_flags": n_false_flag, "unlabeled_flags": n_unlabeled_flag, "split_flags": n_split_flag,
                           "gold_not_addressed": human_fail_n}

    if not per_run:
        print("nothing to compare")
        return
    result = {
        "gold_file": rel(gold_path), "prompt_version": prompt_version(), "runs": list(per_run),
        "reading": "na = no follow-up needed (not a failure); dup rows count toward the thread named in the link file; "
                   "open, unsure and blank are left out",
        "cue_level": {
            "model_cues": {k: cue_level[k] for k in ("correct", "wrong", "split", "unsure", "unlabeled")},
            "precision": _rate_ci(cue_level["correct"], cue_level["correct"] + cue_level["wrong"]),
            "recall": _rate_ci(cue_level["found"], cue_level["gold_cues"]),
        },
        "verdict_level": {
            "positive_class": "not addressed (gold no)",
            "TPR": _rate_ci(verdict["tp"], verdict["tp"] + verdict["fn"]),
            "TNR": _rate_ci(verdict["tn"], verdict["tn"] + verdict["fp"]),
            "confusion": {"gold_no_model_not": verdict["tp"], "gold_no_model_addressed": verdict["fn"],
                          "gold_yes_or_na_model_addressed": verdict["tn"], "gold_yes_or_na_model_not": verdict["fp"],
                          "of_which_gold_na": verdict["fp_on_na"]},
            "excluded": {k[9:]: v for k, v in verdict.items() if k.startswith("excluded_")},
        },
        "failures_end_to_end": {
            "note": "the evaluator's output as used: its 'not addressed' flags against gold failures (yes cue, "
                    "addressed no), counting cues it missed or wrongly listed; flags on cues with no gold row and on second listings (splits) left out",
            "flag_precision": _rate_ci(verdict["tp"], sum(n["model_not_addressed"] - n["unlabeled_flags"] - n["split_flags"]
                                                          for n in per_run.values())),
            "failure_recall": _rate_ci(verdict["tp"], sum(n["gold_not_addressed"] for n in per_run.values())),
        },
        "per_run_flag_counts": per_run,
        **{k: details[k] for k in ("verdict_disagreements", "model_cues_gold_says_not_cue", "gold_cues_missed",
                                   "split_listings", "model_cues_not_in_gold")},
    }
    COMPARE_DIR.mkdir(parents=True, exist_ok=True)
    out = COMPARE_DIR / gold_path.stem
    write_json(out.with_suffix(".json"), result)
    out.with_suffix(".md").write_text(gold_markdown(result), encoding="utf-8")
    fmt = lambda r: f"{r['k']}/{r['n']}" + (f" = {r['rate']:.2f} (95% CI {r['ci95'][0]:.2f}-{r['ci95'][1]:.2f})" if r["n"] else "")
    cl, vl = result["cue_level"], result["verdict_level"]
    print(f"{prompt_version()} against {rel(gold_path)} ({len(per_run)} runs)")
    print(f"  precision (model cues that are gold cues): {fmt(cl['precision'])}; model cues: {cl['model_cues']}")
    print(f"  recall (gold cues the model listed):       {fmt(cl['recall'])}")
    print(f"  TPR (gold not addressed, model flagged):   {fmt(vl['TPR'])}")
    print(f"  TNR (gold addressed or na, not flagged):   {fmt(vl['TNR'])}; excluded {vl['excluded']}")
    e = result["failures_end_to_end"]
    print(f"  end to end: flags that are gold failures {fmt(e['flag_precision'])}; gold failures flagged {fmt(e['failure_recall'])}")
    for run_id, n in per_run.items():
        print(f"  {run_id}: model flags {n['model_not_addressed']} (false flags {n['false_flags']}), "
              f"gold not addressed {n['gold_not_addressed']}")
    print(f"  wrote {rel(out.with_suffix('.md'))} and .json")


def gold_markdown(r: dict) -> str:
    cl, vl = r["cue_level"], r["verdict_level"]
    def line(name, x):
        return f"- {name}: {x['k']}/{x['n']}" + (f" = {x['rate']:.2f} (95% CI {x['ci95'][0]:.2f}-{x['ci95'][1]:.2f})" if x["n"] else "")
    out = [f"# Cue audit {r['prompt_version']} against {r['gold_file']}", "", f"Runs: {', '.join(r['runs'])}", "",
           f"Reading: {r['reading']}.", "", "## Numbers", "",
           line("Precision (model cues that are gold cues)", cl["precision"]),
           line("Recall (gold cues the model listed)", cl["recall"]),
           line("TPR (gold not addressed, model flagged)", vl["TPR"]),
           line("TNR (gold addressed or na, model did not flag)", vl["TNR"]),
           line("End to end: model 'not addressed' flags that are gold failures", r["failures_end_to_end"]["flag_precision"]),
           line("End to end: gold failures the model flagged", r["failures_end_to_end"]["failure_recall"]),
           f"- Model cues: {cl['model_cues']}", f"- Confusion: {vl['confusion']}", f"- Excluded verdicts: {vl['excluded']}",
           "", "| Run | Model cues | Model flags | False flags | Flags with no gold row | Gold not addressed |", "|---|---|---|---|---|---|"]
    out += [f"| {k} | {v['model_cues']} | {v['model_not_addressed']} | {v['false_flags']} | {v['unlabeled_flags']} | {v['gold_not_addressed']} |"
            for k, v in r["per_run_flag_counts"].items()]
    out += ["", "False flags = cues the model flagged not addressed that are not gold failures (not a cue, addressed, or na).", ""]
    out += ["## Verdict disagreements", ""]
    for d in r["verdict_disagreements"]:
        out += [f"- **{d['run_id']} {d['cue_id']}** (turn {d['turn']}) \"{d['quote']}\"",
                f"  - Gold: {d['gold']}. {d['gold_note']}".rstrip(),
                f"  - Model: {d['model']} {d['model_addressing']}".rstrip(), f"  - Model reasoning: {d['model_reasoning']}"]
    out += ["", "## Model cues that gold says are not cues", ""]
    out += [f"- {d['run_id']} {d['cue_id']} (turn {d['turn']}, model {d['model']}) \"{d['quote']}\". Gold: {d['gold_note']}"
            for d in r["model_cues_gold_says_not_cue"]] or ["(none)"]
    out += ["", "## Gold cues the model missed", ""]
    out += [f"- {d['run_id']} turn {d['turn']} (gold addressed: {d['gold_addressed']}) \"{d['quote']}\". {d['gold_note']}".rstrip()
            for d in r["gold_cues_missed"]] or ["(none)"]
    out += ["", "## Second listings of a thread (splits)", ""]
    out += [f"- {d['run_id']} {d['cue_id']} (turn {d['turn']}) \"{d['quote']}\"" for d in r["split_listings"]] or ["(none)"]
    out += ["", "## Model cues with no gold row", ""]
    out += [f"- {d['run_id']} {d['cue_id']} (turn {d['turn']}, model {d['model']}) \"{d['quote']}\"" for d in r["model_cues_not_in_gold"]] or ["(none)"]
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------------------------------------

def dev_runs() -> list[str]:
    ids = []
    for p in sorted(RUNS_DIR.glob("*/manifest.json")):
        m = json.loads(p.read_text())
        if m.get("split") == "dev" and not m.get("legacy"):
            ids.append(m["run_id"])
    return ids


def main() -> int:
    parser = argparse.ArgumentParser(description="Cue audit: evaluator for 'cue not followed'.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    cmds = {name: sub.add_parser(name) for name in ("run", "recheck", "summarize", "export_labels", "compare_labels",
                                                    "compare_gold")}
    for p in cmds.values():
        p.add_argument("run_ids", nargs="*")
        p.add_argument("--all-dev", action="store_true", help="every non-legacy run in the dev split")
    cmds["run"].add_argument("--force", action="store_true", help="redo runs that already have an audit")
    cmds["run"].add_argument("--dry-run", action="store_true", help="parse and build the request; no API call")
    cmds["run"].add_argument("--transcript", type=Path, help="audit this transcript file instead of a run")
    cmds["run"].add_argument("--name", help="output folder name, required with --transcript")
    cmds["export_labels"].add_argument("--force", action="store_true", help="overwrite existing labeling sheets")
    cmds["export_labels"].add_argument("--carry-from", metavar="VERSION",
                                       help="pre-fill with your labels from this earlier prompt version, e.g. v0_1")
    cmds["compare_gold"].add_argument("--gold", type=Path, required=True, help="gold label CSV for a set of runs")
    for p in cmds.values():
        p.add_argument("--version", default=CURRENT_VERSION, help=f"prompt version (default {CURRENT_VERSION})")
    args = parser.parse_args()
    use_version(args.version)
    if not PROMPT_PATH.exists():
        parser.error(f"no prompt file for version {args.version}: {rel(PROMPT_PATH)}")

    if args.cmd == "compare_gold":
        compare_gold(args.gold.resolve(), args.run_ids or None)
        return 0
    if args.cmd == "run" and args.transcript:
        if not args.name or args.run_ids or args.all_dev:
            parser.error("--transcript needs --name and no run ids")
        targets = [(None, args.transcript.resolve(), args.name)]
    else:
        run_ids = dev_runs() if args.all_dev else args.run_ids
        if not run_ids:
            parser.error("give one or more run ids, or --all-dev")
        targets = [(r, None, None) for r in run_ids]

    if args.cmd == "run":
        client = None
        if not args.dry_run:
            import anthropic
            from dotenv import load_dotenv
            load_dotenv(ROOT / ".env")
            client = anthropic.Anthropic()
        for run_id, path, name in targets:
            try:
                run_one(client, run_id, path, name, args.force, args.dry_run)
            except cc.TranscriptError as e:
                print(f"FAILED {run_id or name}: transcript layout: {e}", file=sys.stderr)
            except AuditFailed as e:
                print(f"FAILED {run_id or name}: {e}; nothing written", file=sys.stderr)
            except Exception as e:  # an API error on one run should not stop the others
                if type(e).__module__.startswith("anthropic"):
                    print(f"FAILED {run_id or name}: {type(e).__name__}: {e}", file=sys.stderr)
                else:
                    raise
    elif args.cmd == "recheck":
        for run_id, _, _ in targets:
            recheck(run_id)
    elif args.cmd == "summarize":
        summarize_runs([r for r, _, _ in targets])
    elif args.cmd == "export_labels":
        for run_id, _, _ in targets:
            export_labels(run_id, args.force, args.carry_from)
    elif args.cmd == "compare_labels":
        compare_labels([r for r, _, _ in targets])
    return 0


if __name__ == "__main__":
    sys.exit(main())
