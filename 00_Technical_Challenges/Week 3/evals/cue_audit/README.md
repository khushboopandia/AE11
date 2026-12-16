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
uv run python -m intake_agent.evals.cue_audit export_labels --all-dev   # blank labeling sheets in labels/
#   ... fill in labels/<run_id>.csv, and add missed cues to labels/<run_id>_extra_cues.csv ...
uv run python -m intake_agent.evals.cue_audit compare_labels --all-dev  # precision, recall, TPR, TNR -> compare/
uv run pytest                                                           # unit tests, no API call
```

To label blind, fill in the sheets before opening `runs/<run_id>/audit_checked.json`, which holds the model's
verdicts. In the sheets, `is_cue` and `addressed` take yes, no or unsure (y, n and u also work).

Planted-failure test: copy a transcript, edit it, and audit the copy with
`run --transcript <path> --name planted-<something>`.

## Folders

- `runs/<run_id>/`: `raw_output.json` (the first reply, unchanged), `raw_output_retry.json` (only if there was a
  retry), `audit_checked.json`, `summary.json` and `meta.json`. `meta.json` is written last.
- `labels/`: your labeling sheets. `run` refuses to redo an audit that has a sheet, because the cue ids would
  change under your labels.
- `compare/<split>.md` and `.json`: the numbers plus every disagreement side by side.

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
