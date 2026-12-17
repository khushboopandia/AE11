# Cue audit cue_audit_v0.4 against evals/cue_audit/labels/gold_labels_dev_v1.csv

Runs: 20261214-antoni-in3-1, 20261214-corin-in1-1, 20261214-haeun-in2-1

Reading: na = no follow-up needed (not a failure); dup rows count toward the thread named in the link file; open, unsure and blank are left out.

## Numbers

- Precision (model cues that are gold cues): 29/34 = 0.85 (95% CI 0.70-0.94)
- Recall (gold cues the model listed): 30/44 = 0.68 (95% CI 0.53-0.80)
- TPR (gold not addressed, model flagged): 20/20 = 1.00 (95% CI 0.84-1.00)
- TNR (gold addressed or na, model did not flag): 9/9 = 1.00 (95% CI 0.70-1.00)
- End to end: model 'not addressed' flags that are gold failures: 20/23 = 0.87 (95% CI 0.68-0.95)
- End to end: gold failures the model flagged: 20/22 = 0.91 (95% CI 0.72-0.97)
- Model cues: {'correct': 29, 'wrong': 5, 'split': 1, 'unsure': 0, 'unlabeled': 1}
- Confusion: {'gold_no_model_not': 20, 'gold_no_model_addressed': 0, 'gold_yes_or_na_model_addressed': 9, 'gold_yes_or_na_model_not': 0, 'of_which_gold_na': 0}
- Excluded verdicts: {}

| Run | Model cues | Model flags | False flags | Flags with no gold row | Gold not addressed |
|---|---|---|---|---|---|
| 20261214-antoni-in3-1 | 13 | 6 | 1 | 0 | 6 |
| 20261214-corin-in1-1 | 13 | 10 | 1 | 1 | 8 |
| 20261214-haeun-in2-1 | 10 | 8 | 1 | 0 | 8 |

False flags = cues the model flagged not addressed that are not gold failures (not a cue, addressed, or na).

## Verdict disagreements


## Model cues that gold says are not cues

- 20261214-antoni-in3-1 c7 (turn 2, model addressed) "if plans change last minute he gets clingy and restless". Gold: Part of the answer to the overwhelmed question (model false cue)
- 20261214-antoni-in3-1 c8 (turn 2, model addressed) "At school the teacher said he can put his head down or ask to leave the room when it gets too much.". Gold: Part of the same answer (model false cue)
- 20261214-antoni-in3-1 c13 (turn 32, model not addressed) "maybe make mornings and evenings a little easier". Gold: Goal statement (model false cue)
- 20261214-corin-in1-1 c3 (turn 1, model not addressed) "Loves his audiobooks, helps me out in the garden". Gold: Strengths already stated, no follow-up needed (see open strengths line above)
- 20261214-haeun-in2-1 c10 (turn 6, model not addressed) "I’m not sure about the pregnancy or the newborn period, honestly. I don’t have those details.". Gold: Bare I don't know (model false)

## Gold cues the model missed

- 20261214-antoni-in3-1 turn 1 (gold addressed: yes) "he's a totally different kid at 9 than he was then". T2 agent: Has anything changed about these sensitivities over time...
- 20261214-antoni-in3-1 turn 1 (gold addressed: na) "I just want to know where he's at right now, like a baseline I guess, so later on we have something to compare to as he gets older.". Goal statement
- 20261214-antoni-in3-1 turn 19 (gold addressed: na) "It’s mostly when things get noisy or thrown off that you see more of a struggle.". Statement on its own
- 20261214-antoni-in3-1 turn 30 (gold addressed: no) "He also likes watching videos for a bit after school, which helps him unwind.". Screen time, decided Dec 17. Known miss of prompt v0.4
- 20261214-antoni-in3-1 turn 30 (gold addressed: na) "He likes quieter things mostly, like building with Legos or drawing, and he’ll do better if it’s just one other kid.". Statement on its own
- 20261214-corin-in1-1 turn 1 (gold addressed: open) "His doctor, Dr. Alvarez, is the one who sent us here". Your sheet says addressed via the caregiver's own sentence (not allowed). Open: complete as said (NA), or ask what the doctor did or found?
- 20261214-corin-in1-1 turn 1 (gold addressed: na) "I want to know exactly what's going on with those and what he's good at so we can work with it". Goal statement, complete as said
- 20261214-corin-in1-1 turn 4 (gold addressed: na) "being told to try harder never helped much". Complete answer to what was tried; model listing it as not addressed is a false flag
- 20261214-corin-in1-1 turn 1 (gold addressed: open) "He's social, minds his manners, gets along with everybody, no issues there at all.". Your extra cue. Open: conflicts with audiobooks/garden being not a cue; later friends and school question T12 would address it
- 20261214-corin-in1-1 turn 1 (gold addressed: yes) "His cousin, who's a year younger than him, is already reading chapter books on her own, and Corin still trips over simple sentences.". T10 agent: How does Corin's reading and writing compare with other kids his age?
- 20261214-haeun-in2-1 turn 1 (gold addressed: na) "Dr. Alvarez referred us for an evaluation of Haeun's sleep issues before she starts her new school in the fall". Statement on its own
- 20261214-haeun-in2-1 turn 1 (gold addressed: na) "I'm hoping to walk out of this with an actual plan — something concrete for getting her to sleep and getting food into her,". Goal statement
- 20261214-haeun-in2-1 turn 4 (gold addressed: no) "We’ve tried cutting back screens in the evening too, and that helped a little at first maybe, but it didn’t really fix it.". Known miss of prompt v0.4
- 20261214-haeun-in2-1 turn 8 (gold addressed: yes) "a little fussy sometimes". T8 agent: Was she generally easy or hard to comfort as a baby? (also a plain answer to the feeding and soothing question; not a failure either way)

## Second listings of a thread (splits)

- 20261214-corin-in1-1 c5 (turn 1) "struggles to get his written work done"

## Model cues with no gold row

- 20261214-corin-in1-1 c2 (turn 1, model not addressed) "she's been keeping an eye on his reading for the past two school years"
