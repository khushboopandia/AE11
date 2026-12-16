# Cue audit: script description for Claude Code

Version 0.1 (draft). Goal: run the cue audit prompt (`cue_audit_prompt_v0_1.md`) on a transcript, verify every quote and turn number with code, and report cue rates. The model's claims are never trusted unchecked.

This is for the evaluator for **cue not followed**. Do not change the agent, its prompts, or its planner. The evaluator reads transcripts only.

Constraints that apply to everything below:
- Synthetic data only. Never read, print or commit `.env` or any key. The Anthropic key is set by Khushboo in her own `.env`; read it only through the environment, never echo it.
- The auditor model is Claude (the agent and the simulated caregiver use `gpt-5.4-mini`, so the judge is deliberately a different family). Keep the model name in one config value.
- Prompts live in files and are versioned. Do not paste prompt text into code.

## 1. Inputs and outputs

Input per run: the plain transcript of a run (`### Turn N` blocks, each with `Caregiver:` then `Agent:`; no events, no state, no labels). Use the same plain-transcript generator the reviewer reads.

Per run, write to the run folder (for example `evals/cue_audit/<run_id>/`):
- `raw_output.json`: the model's reply, unmodified.
- `audit_checked.json`: every cue with its check results (section 3).
- `summary.json`: counts and rates (section 4).
- `meta.json`: run id, child, input number, code version tag, transcript sha256, prompt file name and sha256, model name, temperature, timestamp, token counts.

Suggested entry point (adapt to the repo's layout): `uv run python -m intake_agent.evals.cue_audit run <run_id> [<run_id> ...]` and `... summarize <run_id> ...`.

## 2. Parsing the transcript

Parse into an ordered list of messages. Each message has: `idx` (running position), `turn` (from the heading), `speaker` (`Caregiver` or `Agent`), `text`. Within a turn, the Caregiver message comes before the Agent message, so idx increases in reading order. Keep a second index of Agent sentences that end with a question mark (split on sentence boundaries; a message with several questions yields several entries).

Fail loudly if a turn heading is missing or the speaker markers do not match. Do not guess.

## 3. Checks on each cue

Normalize text before comparing: collapse runs of whitespace, convert curly quotes and apostrophes to straight ones, convert en and em dashes to a hyphen, strip leading and trailing whitespace. Comparisons are case-sensitive after that. Do not do fuzzy matching; the point is an exact match.

For every cue in the model's output, record a boolean for each check and a list of failure reasons.

1. **schema_ok**: all fields present with the right types; `area` is one of the allowed names; `kind` is `concern` or `background`; `cue_id` values are unique.
2. **cue_quote_ok**: `quote` is a substring of the Caregiver message in the stated `turn`. The speaker must be Caregiver.
3. **addressing_fields_ok**: if `addressed` is false, `addressing_turn` and `addressing_quote` are both null; if true, both are present.
4. **question_quote_ok** (only if addressed): `addressing_quote` is a substring of the Agent message in `addressing_turn`, and it lies inside a sentence that ends with a question mark (or contains one).
5. **order_ok** (only if addressed): the addressing Agent message has a higher `idx` than the cue's Caregiver message. The Agent reply in the same turn qualifies; an Agent message in an earlier turn does not.
6. **duplicate_flag**: the same normalized quote appears in more than one cue. Flag, do not delete.

A cue is `valid` only if every applicable check passes. Invalid cues are never dropped silently. They stay in `audit_checked.json` with their reasons.

**One retry.** If any cue is invalid, send the model one follow-up message listing the failing cue ids and reasons, and ask for a corrected full JSON. Run the checks again on the corrected output. If cues are still invalid, keep them as invalid and report them. Store both outputs.

**Review aid for "not addressed".** Code cannot prove a cue was never asked about, so the script prepares a lookup for human review: for each not-addressed cue, list the later Agent questions that share at least one content word with the cue quote (drop stop words; match on word stems if easy). Write these as `possible_covers` in `audit_checked.json`. This is an aid for Khushboo and for spot checks, not a verdict, and it must not change the label.

## 4. Summary

Per run, in `summary.json`:
- `n_cues_valid`, `n_cues_invalid`, and `invalid_rate`.
- `n_addressed` and `n_not_addressed`, and `not_addressed_rate` = not_addressed / valid cues.
- The same counts split by `kind` (`concern`, `background`) and by `area`.
- Cues with `area = safety_or_adversity` are counted separately and kept out of the main rates until Khushboo decides how to treat them.
- `n_borderline`, and the rates with borderline cues included and excluded.
- Never report a rate without its count. If there are fewer than 10 valid cues in a group, mark the rate `low_n`.

Across several runs (the three baseline reruns of a case), the aggregate command reports each run's numbers and the mean and range, so run-to-run variation is visible. Do not hide the spread.

## 5. Labeling sheet and validation against Khushboo's labels

Khushboo labels cues herself; she is the ground truth. The model's verdicts must stay hidden while she labels.

**Export labeling sheet** (`export_labels`): a CSV per transcript with one row per valid cue and these columns, in this order:
`run_id, cue_id, turn, quote, is_cue (yes / no / unsure), addressed (yes / no / unsure), addressing_turn, addressing_quote, reason (free text)`.
Leave `is_cue`, `addressed` and the rest blank. Do not include the model's `addressed`, `addressing_turn`, `addressing_quote`, `reasoning`, or `possible_covers` in this file. Provide a second sheet, `extra_cues`, where she can add cues the model missed (turn, quote).

**Compare** (`compare_labels`): read her completed sheets and compute, per set of transcripts (dev, test):
- Cue-level: of the model's cues, how many she marked `is_cue = yes` (precision); of her cues, including those added in `extra_cues`, how many the model also listed (recall). Match a model cue to one of hers when they share a turn and one quote contains the other, or they overlap on at least half their words.
- Verdict-level, on cues both agree are cues: with "not addressed" as the positive class (the failure), report **TPR** (of cues she marked not addressed, the share the model also marked not addressed) and **TNR** (of cues she marked addressed, the share the model marked addressed). Report the counts behind each rate and a simple confidence interval. Exclude `unsure` rows from the verdict-level rates and report how many there were.
- A list of every disagreement with the quotes side by side, for reading.

Dev and test sets are split by case (child), never by turn. Prompt changes are made against dev only; the test set is run once, after the target numbers have been written down.

## 6. Tests the script needs

Unit tests on small made-up transcripts:
- a cue quote that does not appear in the transcript is flagged `cue_quote_ok = false`
- a quote copied from the wrong turn is flagged
- a quote spoken by the Agent used as a cue is flagged
- an addressing question that comes before the cue (earlier turn, or earlier in the same turn) fails `order_ok`
- an addressing quote that is a statement without a question fails `question_quote_ok`
- curly versus straight apostrophes still match after normalization
- a not-addressed cue with a non-null `addressing_quote` fails `addressing_fields_ok`
- the retry path runs once and stops

Planted-failure test (run once the model is wired in): take one real transcript, remove the Agent question that addresses a known cue (or insert a clearly unaddressed cue statement), and confirm the audit flips that cue to not addressed. Confirm the reverse by inserting a clear follow-up question. This tests the prompt, not only the code.

## 7. Out of scope for this script

- Changing the agent, planner, or any prompt of the agent.
- Judging depth of follow-up (that is the thin-topic evaluator).
- Judging whether acknowledgment sentences were empathetic (formulaic acknowledgment evaluator).
- Reading the agent's internal records. The audit works from the transcript only. A cross-check against the agent's extractor records can be added later as a separate command.
