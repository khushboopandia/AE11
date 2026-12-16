# Project status: intake agent error analysis

Last updated: 2026-12-16. Frozen state: git tag `v1-error-analysis` (agent code is the same as tag `v1-baseline`).

## What this project is

The intake agent (`intake_agent/`) is a LangGraph agent that chats with a caregiver before a child's first
pediatric neuropsychology visit and fills in a structured intake. This project finds how it fails, measures those
failures, and fixes them one at a time, so every claim of improvement is backed by numbers. It follows
`PROJECT_SPEC.md` and `TOOLING_SPEC.md` (in the handoff notes): error analysis, then codebook, then
evaluators, then 2 or 3 fixes, each confirmed before and after.

The agent version under study is **V1**. The next agent version, **V2**, will fix one failure mode:
**cue not followed**.

## Done so far

### 1. Run tooling (`intake_agent/runs/`)
Every simulated run is saved to `runs/<run_id>/`, where run_id is `<YYYYMMDD>-<child>-in<input>-<n>`:

| File | What it is |
|---|---|
| `manifest.json` | child, input, models, code version, record and persona hashes, split, end status, turns |
| `events.jsonl` | one line per event: turn, context items, Gate result, section created or updated, question asked, end |
| `raw.log` | the simulator's full log, including state after every turn |
| `transcript.md` | the conversation plus one `[event]` line per agent decision (sections opened and closed, Gate flags) |
| `transcript_plain.md` | the conversation only, as the caregiver saw it; this is what reviewers read |

Commands (run from Week 3):

| Command | What it does |
|---|---|
| `uv run python -m intake_agent.simulate ...` | one simulated run (writes all the files above) |
| `uv run python -m intake_agent.runs.batch --split dev ...` | runs several cases in a row |
| `uv run python -m intake_agent.runs.transcript --all` | regenerates both transcripts from events |
| `uv run python -m intake_agent.runs.backfill simulations/*.log` | converts the old text logs (already done) |

The 9 first-pass runs from before the tooling are backfilled as the `20261213-*` folders (legacy, not used for coding).

### 2. Dev runs
8 fresh V1 runs, one per case, split `dev`: `runs/20261214-*` (Corin, Haeun, Antoni, Freya, Saba, Samir, Amara,
Soraya). Saba is stopped by the safety gate at turn 1 by design. Dev and Priya are not used. Record birth dates
were corrected to match the ages in the openings before these runs.

### 3. Open coding (two readers)
- **Human, blind:** `error_analysis/open_coding/<run_id>.md`, one notes file per run, from `TEMPLATE.md`.
  Blind reading was not fully blind for the first-pass runs; the 8 dev runs were read blind.
- **LLM reviewer:** `error_analysis/open_coding/llm_reviewer/<run_id>.md` plus `.meta.json`. Claude Opus 5.5 reads
  the pre-intake form (`data/records/<child>.json`) and `transcript_plain.md`, with the prompt
  `error_analysis/llm_reviewer/reviewer_prompt_v1.1.md` and `reference_pack_v1.md`. Safety disclosures are out of
  scope for it. The meta file has the model, effort, hashes, token usage and a quote check.
  - Run: `uv run python -m intake_agent.runs.review --all-dev` (`--force` to redo, `--recheck-quotes` to
    re-check quotes without calling the API). Needs `ANTHROPIC_API_KEY` in `Week 3/.env`.
  - Cost for 8 runs: about $2.30.
  - Quote check: some reviewer quotes are close paraphrases, not exact copies. None checked so far were invented.

### 4. Axial coding
`error_analysis/Axial_Coding.xlsx` (edit here) and `error_analysis/axial_coding.csv` (plain-text copy; refresh with
`uv run python -m intake_agent.runs.export_coding`). The coding is based mainly on the LLM reviewer's notes, which
cover what the human reading found. 104 rows across 7 cases (Saba has none), 12 modes:

| Mode | Rows | Cases |
|---|---|---|
| cue not followed | 33 | 7 |
| repeat | 22 | 6 |
| thin topic | 14 | 7 |
| formulaic acknowledgment | 10 | 7 |
| closing | 7 | 7 |
| garbled wording | 4 | 4 |
| compound question | 3 | 3 |
| stated concern never addressed | 3 | 3 |
| topic too widely covered | 3 | 3 |
| low-yield question | 2 | 2 |
| misfit question | 2 | 2 |
| disjointed structure | 1 | 1 |

Rows are not occurrences: one row can cover several turns. Rows may carry more than one mode. Turn numbers in the
notes are not all checked; the notes text is the evidence that matters.

### 5. Codebook
`error_analysis/CODEBOOK.md` is a **v0.1 skeleton**: definitions, counts, two example rows per mode, the Parked items
and 9 open proposals. Include and exclude rules, responsible node and severity are still `TODO`. It is now edited
by hand (do not regenerate it).

`error_analysis/seed_hypotheses.md` (the first-pass problem list) has not been compared with the codebook yet.

## Next: evaluator for "cue not followed", then the V2 fix

Plan: build one evaluator for **cue not followed**, measure V1, fix the cause in the agent (V2), measure again.

Before and while building it:
1. **Pin down the definition.** Cue not followed is a third of all rows and mixes missed emotional cues, missed
   clinical cues, the caregiver's own explanation being dropped, and abrupt topic jumps. Decide whether to split it,
   and write its include and exclude rules in `CODEBOOK.md`, before building the evaluator.
2. **Validate the evaluator against human labels** before using it to judge a fix. The 33 coded rows are positive
   examples; it also needs negative examples (cues the agent did follow), so a judge that flags everything is caught.
3. **More runs for a baseline.** One run per case is thin; the agent varies a lot between runs. Plan 3 runs per case
   for V1, and the same for V2.
4. **Set up the test set now.** Tune the fix on dev runs, then confirm it once on runs it was never tuned on.
   Decide which runs those are before any V2 work.

Possible starting points (not checked yet): the planner follows a fixed section order, and the assessor only tracks
what the current section still needs, so a cue outside that list may be dropped. Several notes describe an abrupt
jump to pregnancy and birth right after a cue.

## Rules that still apply
- V1 agent code is frozen. Prompt changes need approval, one at a time, with the current and proposed text side by
  side.
- Data is synthetic. Never commit `.env` or keys; no absolute paths in committed files.
- Khushboo runs simulations and API calls herself.

## Open items
- `Week 2/.env.example` and `Week 3/.env.example` hold real API keys and are modified but not committed. Restore
  them with `git checkout --` (keys stay in the `.env` files), and rotate any key that was ever pushed.
- `simulations/` (old text logs) is not committed: the logs contain absolute paths, and their content is already in
  `runs/20261213-*`.
- `data/HealthWellnessGuide.txt` shows as deleted; it predates this work.
- Prompt idea for later: ask the reviewer or annotator to copy quotes exactly (paraphrases without quote marks).
- Codebook TODOs, Parked items (2 for a clinician), and the comparison with `seed_hypotheses.md`.
- Tooling still to build from the spec: annotation validator and report script (step 4), `summarize_runs.py` refactor
  (step 5, file not found locally), LLM annotator against the codebook (step 6).
