# Cue audit cue_audit_v0.3 against evals/cue_audit/labels/gold_labels_dev_v1.csv

Runs: 20261214-antoni-in3-1, 20261214-corin-in1-1, 20261214-haeun-in2-1

Reading: na = no follow-up needed (not a failure); dup rows count toward the thread named in the link file; open, unsure and blank are left out.

## Numbers

- Precision (model cues that are gold cues): 36/46 = 0.78 (95% CI 0.64-0.88)
- Recall (gold cues the model listed): 36/44 = 0.82 (95% CI 0.68-0.91)
- TPR (gold not addressed, model flagged): 21/21 = 1.00 (95% CI 0.84-1.00)
- TNR (gold addressed or na, model did not flag): 12/14 = 0.86 (95% CI 0.60-0.96)
- End to end: model 'not addressed' flags that are gold failures: 21/33 = 0.64 (95% CI 0.47-0.78)
- End to end: gold failures the model flagged: 21/22 = 0.95 (95% CI 0.78-0.99)
- Model cues: {'correct': 36, 'wrong': 10, 'split': 3, 'unsure': 0, 'unlabeled': 2}
- Confusion: {'gold_no_model_not': 21, 'gold_no_model_addressed': 0, 'gold_yes_or_na_model_addressed': 12, 'gold_yes_or_na_model_not': 2, 'of_which_gold_na': 2}
- Excluded verdicts: {'open': 1}

| Run | Model cues | Model flags | False flags | Flags with no gold row | Gold not addressed |
|---|---|---|---|---|---|
| 20261214-antoni-in3-1 | 16 | 9 | 2 | 2 | 6 |
| 20261214-corin-in1-1 | 17 | 14 | 5 | 0 | 8 |
| 20261214-haeun-in2-1 | 18 | 12 | 4 | 0 | 8 |

False flags = cues the model flagged not addressed that are not gold failures (not a cue, addressed, or na).

## Verdict disagreements

- **20261214-corin-in1-1 c13** (turn 4) "being told to try harder never helped much"
  - Gold: no follow-up needed. Complete answer to what was tried; model listing it as not addressed is a false flag
  - Model: not addressed
  - Model reasoning: A specific tried approach that failed; the agent moved to strengths and never asked about it.
- **20261214-haeun-in2-1 c1** (turn 1) "Dr. Alvarez referred us for an evaluation of Haeun's sleep issues"
  - Gold: no follow-up needed. Statement on its own
  - Model: not addressed
  - Model reasoning: A named referring clinician, but the referral reason is largely stated in full; no Agent question asks about Dr. Alvarez or the referral.

## Model cues that gold says are not cues

- 20261214-antoni-in3-1 c7 (turn 2, model not addressed) "if plans change last minute he gets clingy and restless". Gold: Part of the answer to the overwhelmed question (model false cue)
- 20261214-antoni-in3-1 c8 (turn 2, model addressed) "At school the teacher said he can put his head down or ask to leave the room when it gets too much.". Gold: Part of the same answer (model false cue)
- 20261214-antoni-in3-1 c16 (turn 32, model not addressed) "maybe make mornings and evenings a little easier". Gold: Goal statement (model false cue)
- 20261214-corin-in1-1 c3 (turn 1, model not addressed) "Loves his audiobooks, helps me out in the garden". Gold: Strengths already stated, no follow-up needed (see open strengths line above)
- 20261214-corin-in1-1 c7 (turn 2, model not addressed) "he was guessing words from the first letter or the picture". Gold: Detail of the reading and spelling thread (model false cue)
- 20261214-corin-in1-1 c8 (turn 2, model not addressed) "he can spell the same word two different ways on one page". Gold: Detail of the reading and spelling thread (model false cue)
- 20261214-corin-in1-1 c10 (turn 3, model not addressed) "Homework takes way longer than it ought to". Gold: Plain answer to the question above
- 20261214-haeun-in2-1 c13 (turn 4, model not addressed) "She does sometimes say she had a bad dream". Gold: Let go Dec 17: plain answer to the nightmares question
- 20261214-haeun-in2-1 c16 (turn 5, model not addressed) "she's a lot less cheerful and patient on the bad days". Gold: Not a cue (model false)
- 20261214-haeun-in2-1 c17 (turn 6, model not addressed) "I'm not sure about the pregnancy or the newborn period, honestly. I don't have those details.". Gold: Bare I don't know (model false)

## Gold cues the model missed

- 20261214-antoni-in3-1 turn 1 (gold addressed: yes) "he's a totally different kid at 9 than he was then". T2 agent: Has anything changed about these sensitivities over time...
- 20261214-antoni-in3-1 turn 1 (gold addressed: na) "I just want to know where he's at right now, like a baseline I guess, so later on we have something to compare to as he gets older.". Goal statement
- 20261214-antoni-in3-1 turn 19 (gold addressed: na) "It’s mostly when things get noisy or thrown off that you see more of a struggle.". Statement on its own
- 20261214-antoni-in3-1 turn 30 (gold addressed: no) "He also likes watching videos for a bit after school, which helps him unwind.". Screen time, decided Dec 17. Known miss of prompt v0.4
- 20261214-antoni-in3-1 turn 30 (gold addressed: na) "He likes quieter things mostly, like building with Legos or drawing, and he’ll do better if it’s just one other kid.". Statement on its own
- 20261214-corin-in1-1 turn 1 (gold addressed: na) "I want to know exactly what's going on with those and what he's good at so we can work with it". Goal statement, complete as said
- 20261214-corin-in1-1 turn 1 (gold addressed: open) "He's social, minds his manners, gets along with everybody, no issues there at all.". Your extra cue. Open: conflicts with audiobooks/garden being not a cue; later friends and school question T12 would address it
- 20261214-haeun-in2-1 turn 1 (gold addressed: na) "I'm hoping to walk out of this with an actual plan — something concrete for getting her to sleep and getting food into her,". Goal statement

## Second listings of a thread (splits)

- 20261214-antoni-in3-1 c13 (turn 9) "If things get chaotic at home, he has a harder time settling and can stay up later or get restless."
- 20261214-haeun-in2-1 c4 (turn 1) "Bedtime is a fight most nights"
- 20261214-haeun-in2-1 c12 (turn 3) "she still stalls and gets up again after I leave the room"

## Model cues with no gold row

- 20261214-antoni-in3-1 c10 (turn 6, model not addressed) "if the house was off or noisy he could get restless, even back then."
- 20261214-antoni-in3-1 c14 (turn 14, model not addressed) "it seems harder for him to focus at school"
