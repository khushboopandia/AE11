# Cue audit (evaluator for "cue not followed")

A Claude model lists the caregiver's cues in a transcript and says whether the interviewer ever asked about each one.
Code then checks every quote, turn number and order claim before anything is counted. The spec is in
`CUE_AUDIT_SCRIPT_SPEC.md` and the prompt is in `prompts/` (only the text between its start and end headings is sent).
The code is in `intake_agent/evals/` (`cue_checks.py` for the checks, `cue_audit.py` for the command line).

## Steps

```bash
uv run python -m intake_agent.evals.cue_audit run --all-dev --dry-run   # parse the transcripts, no API call
uv run python -m intake_agent.evals.cue_audit run --all-dev             # audit the 8 dev runs (Anthropic key in .env)
uv run python -m intake_agent.evals.cue_audit summarize --all-dev       # counts and rates per run
uv run python -m intake_agent.evals.cue_audit export_labels --all-dev   # blank labeling sheets in labels/<version>/
#   ... fill in labels/<version>/<run_id>.csv, add missed cues to <run_id>_extra_cues.csv ...
uv run python -m intake_agent.evals.cue_audit compare_labels --all-dev  # precision, recall, TPR, TNR -> compare/<version>/
uv run pytest                                                           # unit tests, no API call
```

To label blind, fill in the sheets before opening `runs/<version>/<run_id>/audit_checked.json`, which holds the model's
verdicts. In the sheets, `is_cue` and `addressed` take yes, no or unsure (y, n and u also work).

Planted-failure test: copy a transcript, edit it, and audit the copy with
`run --transcript <path> --name planted-<something>`.

## Prompt versions

Each prompt version has its own folders, so labels made on one version's cue list stay with it. Every command takes
`--version` (default: `v0_4`, the finalized evaluator prompt). After a prompt change, rerun and carry your labels over:

```bash
uv run python -m intake_agent.evals.cue_audit run 20261214-corin-in1-1                            # current version
uv run python -m intake_agent.evals.cue_audit export_labels 20261214-corin-in1-1 --carry-from v0_1
```

Rows whose cue matches an earlier labeled cue (same turn, quotes_match) are pre-filled with your earlier labels;
the `carried_from` column says from where, and `new` marks the rows still to label. Earlier cues you marked as cues
that the new list lacks are moved to the extra-cues sheet. Check carried rows where the prompt's definitions changed.

| Version | Change |
|---|---|
| v0_1 | First version; all 8 dev runs audited, Corin labeled |
| v0_2 | Triggers (what sets a concern off) named in three places; not run |
| v0_3 | Run on Corin, Haeun, Antoni. After Corin: specific strengths can be cues; "nothing specific to ask" is not a cue; caregiver repeating a cue does not address it; v0.2's sentence on details of a listed thread removed |
| v0_4 | **Finalized as the evaluator (Dec 17).** Run on the 3 dev runs. New step 3 in "How to work": drop a cue that only answers the question above it, only details a listed cue, or is complete as said. Aim: fewer false "not addressed" |
| v0_5 | Tried, not adopted. Run on the 3 dev runs. Step 3 also keeps an answer that points to something clinically relevant not yet described (v0.4 dropped Haeun's screens and Corin's cousin) |

## Gold labels (one file per set)

`labels/gold_labels_dev_v1.csv` is the dev-set gold (Corin, Haeun, Antoni), the file the prompt was tuned against.
It is matched to the model's cues by turn and quote, not by cue id, so it works for any prompt version:

```bash
uv run python -m intake_agent.evals.cue_audit compare_gold --gold evals/cue_audit/labels/gold_labels_dev_v1.csv --version v0_4
```

How its values are read: `dup` rows count toward the thread named in `gold_labels_dev_v1_dup_links.csv` (built from
the gold notes); `na` means no follow-up was needed and counts as not a failure; `open`, `unsure` and blank are left
out. Besides cue precision and recall and verdict TPR and TNR, it reports the end-to-end numbers that matter for the
evaluator: how many of the model's "not addressed" flags are gold failures, and how many gold failures it flags.
Output: `compare/<version>/gold_labels_dev_v1.md` and `.json`.

## Folders

- `runs/<version>/<run_id>/`: `raw_output.json` (the first reply, unchanged), `raw_output_retry.json` (only if there was a
  retry), `audit_checked.json`, `summary.json` and `meta.json`. `meta.json` is written last.
- `labels/<version>/`: your labeling sheets. `run` refuses to redo an audit that has a sheet, because the cue ids would
  change under your labels.
- `compare/<version>/<split>.md` and `.json`: the numbers plus every disagreement side by side.

## Choices made while building (not in the spec)

- **Model:** Claude Opus 5.5 at effort high, the same as the reviewer, with adaptive thinking and the server-side
  fallback on a refusal. The model does not accept a temperature, so `meta.json` records it as null.
- **Literal `\n`:** the opening caregiver message of every run contains a literal `\n` (the two characters, carried
  over from the input files). Quote matching treats it as a space.
- **Speaker markers:** the transcripts mark speakers as `**Caregiver:**` and `**Agent:**`, while the prompt says
  "Caregiver:" and "Agent:". The prompt was not changed.
- **Questions:** an addressing quote passes `question_quote_ok` when it overlaps an Agent sentence that contains a
  "?". Sentences are split after `.`, `!` and `?`.
- **Duplicates:** `duplicate_flag` marks a cue but does not make it invalid, and it does not trigger the retry.
- **Retry:** the retry also runs when the first reply is not valid JSON. If the retry's output parses, it is used,
  even when some cues are still invalid; the first attempt is kept in `audit_checked.json` under `first_attempt`.
- **Quote match in compare:** an added cue matches a model cue when they are on the same turn and either one quote
  contains the other, or they share at least half the words of the longer quote.
- **Confidence intervals:** 95% Wilson intervals.
- **Recheck:** `recheck` redoes the checks on the stored replies after a checker fix, with no API call.
