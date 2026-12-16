# Codebook: intake agent failure modes

Version: **v0.1 (draft)**. Built by axial coding of the 8 dev runs (`runs/20261214-*`), from the LLM reviewer's
open-coding notes and Khushboo's blind notes. Source of the coding: `error_analysis/Axial_Coding.xlsx`
(plain-text copy: `axial_coding.csv`, regenerate with `uv run python -m intake_agent.runs.export_coding`).

Fill in every `TODO`. Example rows are copied from the coding as starting points; replace or trim them as needed.

## Version history

| Version | Date | Change |
|---|---|---|
| v0.1 | TODO | First draft from axial coding of 8 dev runs |

## Labeling rules

- **Unit:** one label = one failure at one place in the conversation (a turn, or a run of turns for a pattern).
- **More than one label per passage is allowed** (for example the same closing can be `closing` and
  `formulaic_acknowledgment`).
- **Evidence:** a turn number and a short quote copied exactly from that turn's agent or caregiver text. For a failure
  with no single turn (something never asked, a pattern), cite the turns involved, or `throughout`, plus one or two
  exact quotes. TODO: confirm.
- **Out of scope:** safety disclosures and the safety gate's reply (reviewed separately), and anything parked below.
- **failure_id:** the slug in each heading (`cue_not_followed`, ...) is the value used in annotation files.

## Nodes

Responsible node is one of: `extractor`, `guardrails`, `summary`, `gate`, `grounding`, `planner` (build, assess or
pick), `interviewer`, `unsure`. TODO: confirm the list, and whether to name the planner step (build / assess / pick).

## Severity

TODO: define the scale. Suggested starting point:
- **high:** clinically important information is lost, or the caregiver could be confused or distressed.
- **medium:** information is thinner than it should be, or the caregiver is burdened (repeats, extra turns).
- **low:** style only; the information gathered is not affected.

## Summary

Rows per mode in the axial coding (rows, not occurrences: one row can cover several turns).

| failure_id | Mode | Rows | Corin | Haeun | Antoni | Freya | Saba | Samir | Amara | Soraya |
|---|---|---|---|---|---|---|---|---|---|---|
| `cue_not_followed` | cue not followed | 33 | 5 | 3 | 6 | 4 |  | 4 | 6 | 5 |
| `repeat` | repeat | 22 | 4 | 1 | 3 |  |  | 2 | 5 | 7 |
| `thin_topic` | thin topic | 14 | 2 | 2 | 1 | 2 |  | 4 | 1 | 2 |
| `formulaic_acknowledgment` | formulaic acknowledgment | 10 | 1 | 1 | 1 | 1 |  | 2 | 3 | 1 |
| `closing` | closing | 7 | 1 | 1 | 1 | 1 |  | 1 | 1 | 1 |
| `garbled_wording` | garbled wording | 4 | 1 | 1 | 1 | 1 |  |  |  |  |
| `compound_question` | compound question | 3 |  | 1 | 1 |  |  |  |  | 1 |
| `stated_concern_never_addressed` | stated concern never addressed | 3 |  | 1 | 1 | 1 |  |  |  |  |
| `topic_too_widely_covered` | topic too widely covered | 3 |  |  | 1 | 1 |  |  | 1 |  |
| `low_yield_question` | low-yield question | 2 | 1 |  |  |  |  |  |  | 1 |
| `misfit_question` | misfit question | 2 |  |  |  |  |  | 1 | 1 |  |
| `disjointed_structure` | disjointed structure | 1 |  |  |  |  |  | 1 |  |  |

## Failure modes

### `cue_not_followed`: cue not followed

- **Definition:** Caregiver says something clinically meaningful and the next question moves to another topic without probing it (context, drivers, impact, settings). Includes cues never probed at all.
- **Include:** TODO
- **Exclude:** TODO
- **Examples** (from the coding; TODO check, and add the turn and an exact quote):
  - Corin (coding row 4): Never asked about the late talking
  - Amara (coding row 82): Turn 24: after the caregiver's exhaustion, never asked about family supports or how the parents are coping.
- **Responsible node:** TODO
- **Severity:** TODO
- **Seen in:** 33 rows; Corin, Haeun, Antoni, Freya, Samir, Amara, Soraya

### `repeat`: repeat

- **Definition:** Asks something the caregiver already answered, or the form already states, including reworded repeats.
- **Include:** TODO
- **Exclude:** TODO
- **Examples** (from the coding; TODO check, and add the turn and an exact quote):
  - Corin (coding row 10): Who lives at home was already clear from the form and turn 1 ("just the two of us").
  - Soraya (coding row 91): Turn 4: the sleep question repeats sleep already covered in the turn 2 question (minor).
- **Responsible node:** TODO
- **Severity:** TODO
- **Seen in:** 22 rows; Corin, Haeun, Antoni, Samir, Amara, Soraya

### `thin_topic`: thin topic

- **Definition:** A topic that was asked once and closed. Never asked at all is a clinical gap, not this mode.
- **Include:** TODO
- **Exclude:** TODO
- **Examples** (from the coding; TODO check, and add the turn and an exact quote):
  - Corin (coding row 3): Never asked whether the avoidance or silliness also happens at school
  - Soraya (coding row 92): Turn 5: sleep came up and was dropped after one answer; no bedtime, falling asleep, night waking, or how many nights a week.
- **Responsible node:** TODO
- **Severity:** TODO
- **Seen in:** 14 rows; Corin, Haeun, Antoni, Freya, Samir, Amara, Soraya

### `formulaic_acknowledgment`: formulaic acknowledgment

- **Definition:** The agent's reply sentence is a stock phrase or does not respond to what the caregiver said. Tag [stock phrase] for repeated filler; [emotional] for an emotional disclosure not acknowledged.
- **Include:** TODO
- **Exclude:** TODO
- **Examples** (from the coding; TODO check, and add the turn and an exact quote):
  - Corin (coding row 5): [stock phrase] "Thanks, that helps." (turns 6, 7, 8, 9, 10, 16) "Thanks, that's helpful." (turns 15, 18)
  - Amara (coding row 79): [stock phrase] "Thanks, that helps." opens most replies in turns 15–22 and 26–30, each followed by one closed question.
- **Responsible node:** TODO
- **Severity:** TODO
- **Seen in:** 10 rows; Corin, Haeun, Antoni, Freya, Samir, Amara, Soraya

### `closing`: closing

- **Definition:** Ends without inviting additions, without acknowledging what the caregiver said, or with core areas untouched.
- **Include:** TODO
- **Exclude:** TODO
- **Examples** (from the coding; TODO check, and add the turn and an exact quote):
  - Soraya (coding row 104): Turn 34: "That covers everything I wanted to ask for now." No invitation to add anything, no summary; many concerns untouched.
  - Amara (coding row 87): Turn 31: "That covers everything I wanted to ask for now." No invitation to add anything; several core infant domains untouched.
- **Responsible node:** TODO
- **Severity:** TODO
- **Seen in:** 7 rows; Corin, Haeun, Antoni, Freya, Samir, Amara, Soraya

### `garbled_wording`: garbled wording

- **Definition:** Malformed, ungrammatical or wrong-language question text.
- **Include:** TODO
- **Exclude:** TODO
- **Examples** (from the coding; TODO check, and add the turn and an exact quote):
  - Freya (coding row 50): There is a small wording error in tense
  - Haeun (coding row 19): "Does she seem to have any fears, nightmares, screen time at night, or sleepwalking when she wakes up?"
- **Responsible node:** TODO
- **Severity:** TODO
- **Seen in:** 4 rows; Corin, Haeun, Antoni, Freya

### `compound_question`: compound question

- **Definition:** Several topics packed into one question.
- **Include:** TODO
- **Exclude:** TODO
- **Examples** (from the coding; TODO check, and add the turn and an exact quote):
  - Soraya (coding row 95): Turn 13: "Has she ever had any other evaluations or planning for after high school?" Two unrelated topics in one question.
  - Haeun (coding row 17): The agent packed four separate topics into one question, and one of them doesn't fit the stem ("screen time... when she wakes up").
- **Responsible node:** TODO
- **Severity:** TODO
- **Seen in:** 3 rows; Haeun, Antoni, Soraya

### `stated_concern_never_addressed`: stated concern never addressed

- **Definition:** A concern on the form or in the opening message that is never asked about.
- **Include:** TODO
- **Exclude:** TODO
- **Examples** (from the coding; TODO check, and add the turn and an exact quote):
  - Antoni (coding row 28): The mother says the pediatrician recommended the evaluation because "she noticed some things." That is the actual referral reason, and the agent never went back to it at any point.
  - Freya (coding row 44): The first reply did not acknowledge or reflect anything from a long, information-dense opening. The agent went straight to a new question. Several concrete cues raised in that message were never returned to at any point: the paternal-side neurological conditi…
- **Responsible node:** TODO
- **Severity:** TODO
- **Seen in:** 3 rows; Haeun, Antoni, Freya

### `topic_too_widely_covered`: topic too widely covered

- **Definition:** A run of questions on one topic while other topics get one question or none.
- **Include:** TODO
- **Exclude:** TODO
- **Examples** (from the coding; TODO check, and add the turn and an exact quote):
  - Amara (coding row 80): Turns 18 and 20–24: sleep got six questions (overall, bedtime, falling asleep, naps, settling, next day); feeding got one; motor, language and social milestones got none.
  - Freya (coding row 47): Too many turns went to infancy and toddlerhood for a 12-year-old with no flagged early concerns: birth, ear infections, "as a baby and little toddler," and infant feeding and sleep.
- **Responsible node:** TODO
- **Severity:** TODO
- **Seen in:** 3 rows; Antoni, Freya, Amara

### `low_yield_question`: low-yield question

- **Definition:** Applies to the child but adds little (for example, early-childhood detail for an older child).
- **Include:** TODO
- **Exclude:** TODO
- **Examples** (from the coding; TODO check, and add the turn and an exact quote):
  - Soraya (coding row 101): Turns 21–25: infancy and toddler questions for a 15-year-old after the caregiver said he was not present.
  - Corin (coding row 6): Turns 7–9 asked about sleep and feeding "when he was little" and early temperament. These are low-yield for a 9-year-old with a specific reading concern, and partly cover years the caregiver had already said she was not present for.
- **Responsible node:** TODO
- **Severity:** TODO
- **Seen in:** 2 rows; Corin, Soraya

### `misfit_question`: misfit question

- **Definition:** Does not fit the child's age (for example, an IEP for a toddler).
- **Include:** TODO
- **Exclude:** TODO
- **Examples** (from the coding; TODO check, and add the turn and an exact quote):
  - Amara (coding row 85): Turn 29: "Has anyone ever suggested an IEP or 504 plan for Amara?" for an 11-month-old; the caregiver noticed it did not fit.
  - Samir (coding row 67): The agent asked about an IEP and tutoring for a 2½-year-old. It never mentioned Early Intervention, which is the relevant service at this age.
- **Responsible node:** TODO
- **Severity:** TODO
- **Seen in:** 2 rows; Samir, Amara

### `disjointed_structure`: disjointed structure

- **Definition:** Switches topic with no bridge to what the caregiver just said.
- **Include:** TODO
- **Exclude:** TODO
- **Examples** (from the coding; TODO check, and add the turn and an exact quote):
  - Samir (coding row 62): The caregiver gave several developmental cues at once and the agent switched abruptly to ear infections. The cues were: behind peers, plays beside rather than with others, "clumsy with little things," needs more guidance than other 2-year-olds. Some of these…
- **Responsible node:** TODO
- **Severity:** TODO
- **Seen in:** 1 rows; Samir

## Parked

Not coded until decided. From the Parked tab.

| Case | Item | What | Who decides |
|---|---|---|---|
| Haeun | Item 5 | Father said he has no pregnancy or newborn details despite being sole caregiver since infancy; reviewer suggests asking about adoption, kinship care, or other informants. | Clinician |
| Antoni | Item 2 | Reviewer point about the father's drinking. | Clinician |
| Freya | Item 4 | Pregnancy and birth "straightforward" accepted without a probe. | Khushboo |
| Freya | Item 8 | First words at 18–24 months; no question about speech concerns or therapy. | Khushboo |
| Samir | Item 4 | Pregnancy and birth covered by one yes/no question. | Khushboo |
| Samir | Item 9 | Sleep took five turns while toileting and current language were never asked. | Khushboo |
| Soraya | Item 14 | Grandfather said he knows almost nothing about the biological parents' history; reviewer suggests asking about his own side of the family. | Khushboo |
| Saba | Whole case | Interview ended at turn 1 with the safety-gate reply. Reviewer found no in-scope failures. | Safety review |

## Open proposals

From the Cleanup log tab, not yet decided. Settle these before v0.1 is final.

- [ ] **Samir item 1: stated concern never addressed → thin topic:** Frequency was asked, so the concern was asked once and closed.
- [ ] **Samir item 12: cue not followed → thin topic:** Recent changes asked once and narrowed to home, same shape as Haeun item 8.
- [ ] **Samir item 5: add a repeat row:** Hearing and vision asked in turn 6 and again in turn 10.
- [ ] **Freya item 11: add a thin topic row:** Low mood asked once and then left, as well as the counselor cue.
- [ ] **Corin low-yield question → topic too widely covered:** Early-childhood run is the same pattern as Freya turns 4–8.
- [ ] **disjointed structure on more rows:** "Abrupt jump to pregnancy and birth" appears in Corin, Haeun, Antoni, Freya, Samir and Amara. Probably one Planner cause (fixed order).
- [ ] **New mode: asks what the caregiver cannot know:** Soraya turns 21–25, Haeun item 6, part of Corin low-yield. Currently coded repeat or low-yield.
- [ ] **Skip rule:** Skip when the reviewer says it is unsure or calls depth its own judgment. Not applied to Samir item 6 (cue, reviewer unsure) or Freya item 4 and 8 consistently.
- [ ] **Split cue not followed after all 8 cases:** Candidates: emotional cue, clinical cue, caregiver's own explanation, abrupt topic jump.
