# Cue audit cue_audit_v0.5 against evals/cue_audit/labels/gold_labels_dev_v1.csv

Runs: 20261214-antoni-in3-1, 20261214-corin-in1-1, 20261214-haeun-in2-1

Reading: na = no follow-up needed (not a failure); dup rows count toward the thread named in the link file; open, unsure and blank are left out.

## Numbers

- Precision (model cues that are gold cues): 28/35 = 0.80 (95% CI 0.64-0.90)
- Recall (gold cues the model listed): 29/44 = 0.66 (95% CI 0.51-0.78)
- TPR (gold not addressed, model flagged): 20/20 = 1.00 (95% CI 0.84-1.00)
- TNR (gold addressed or na, model did not flag): 7/7 = 1.00 (95% CI 0.65-1.00)
- End to end: model 'not addressed' flags that are gold failures: 20/26 = 0.77 (95% CI 0.58-0.89)
- End to end: gold failures the model flagged: 20/22 = 0.91 (95% CI 0.72-0.97)
- Model cues: {'correct': 28, 'wrong': 7, 'split': 1, 'unsure': 0, 'unlabeled': 3}
- Confusion: {'gold_no_model_not': 20, 'gold_no_model_addressed': 0, 'gold_yes_or_na_model_addressed': 7, 'gold_yes_or_na_model_not': 0, 'of_which_gold_na': 0}
- Excluded verdicts: {'open': 1}

| Run | Model cues | Model flags | False flags | Flags with no gold row | Gold not addressed |
|---|---|---|---|---|---|
| 20261214-antoni-in3-1 | 15 | 8 | 1 | 2 | 6 |
| 20261214-corin-in1-1 | 11 | 10 | 1 | 1 | 8 |
| 20261214-haeun-in2-1 | 13 | 11 | 3 | 0 | 8 |

False flags = cues the model flagged not addressed that are not gold failures (not a cue, addressed, or na).

## Verdict disagreements


## Model cues that gold says are not cues

- 20261214-antoni-in3-1 c8 (turn 2, model addressed) "if plans change last minute he gets clingy and restless". Gold: Part of the answer to the overwhelmed question (model false cue)
- 20261214-antoni-in3-1 c9 (turn 2, model addressed) "At school the teacher said he can put his head down or ask to leave the room when it gets too much.". Gold: Part of the same answer (model false cue)
- 20261214-antoni-in3-1 c15 (turn 32, model not addressed) "maybe make mornings and evenings a little easier". Gold: Goal statement (model false cue)
- 20261214-corin-in1-1 c3 (turn 1, model not addressed) "Loves his audiobooks, helps me out in the garden". Gold: Strengths already stated, no follow-up needed (see open strengths line above)
- 20261214-haeun-in2-1 c9 (turn 4, model not addressed) "She does sometimes say she had a bad dream". Gold: Let go Dec 17: plain answer to the nightmares question
- 20261214-haeun-in2-1 c12 (turn 5, model not addressed) "a lot less cheerful and patient on the bad days". Gold: Not a cue (model false)
- 20261214-haeun-in2-1 c13 (turn 6, model not addressed) "about the pregnancy or the newborn period, honestly". Gold: Bare I don't know (model false)

## Gold cues the model missed

- 20261214-antoni-in3-1 turn 1 (gold addressed: yes) "he's a totally different kid at 9 than he was then". T2 agent: Has anything changed about these sensitivities over time...
- 20261214-antoni-in3-1 turn 1 (gold addressed: na) "I just want to know where he's at right now, like a baseline I guess, so later on we have something to compare to as he gets older.". Goal statement
- 20261214-antoni-in3-1 turn 19 (gold addressed: na) "It’s mostly when things get noisy or thrown off that you see more of a struggle.". Statement on its own
- 20261214-antoni-in3-1 turn 20 (gold addressed: yes) "though he gets cranky or clingy when he’s overtired or the evening goes sideways". T21 agent: How often do those cranky or clingy times happen?
- 20261214-antoni-in3-1 turn 30 (gold addressed: no) "He also likes watching videos for a bit after school, which helps him unwind.". Screen time, decided Dec 17. Known miss of prompt v0.4
- 20261214-antoni-in3-1 turn 30 (gold addressed: na) "He likes quieter things mostly, like building with Legos or drawing, and he’ll do better if it’s just one other kid.". Statement on its own
- 20261214-corin-in1-1 turn 1 (gold addressed: na) "I want to know exactly what's going on with those and what he's good at so we can work with it". Goal statement, complete as said
- 20261214-corin-in1-1 turn 3 (gold addressed: no) "He avoids reading out loud if he can, and when it’s his turn he gets quiet or starts being silly.".
- 20261214-corin-in1-1 turn 3 (gold addressed: na) "If I sit with him and read together, or let him use audiobooks, he does much better.". Corrected from No to NA (no follow-up needed); model says addressed T22, no failure either way
- 20261214-corin-in1-1 turn 4 (gold addressed: na) "being told to try harder never helped much". Complete answer to what was tried; model listing it as not addressed is a false flag
- 20261214-corin-in1-1 turn 1 (gold addressed: open) "He's social, minds his manners, gets along with everybody, no issues there at all.". Your extra cue. Open: conflicts with audiobooks/garden being not a cue; later friends and school question T12 would address it
- 20261214-corin-in1-1 turn 1 (gold addressed: yes) "His cousin, who's a year younger than him, is already reading chapter books on her own, and Corin still trips over simple sentences.". T10 agent: How does Corin's reading and writing compare with other kids his age?
- 20261214-haeun-in2-1 turn 1 (gold addressed: na) "Dr. Alvarez referred us for an evaluation of Haeun's sleep issues before she starts her new school in the fall". Statement on its own
- 20261214-haeun-in2-1 turn 1 (gold addressed: na) "I'm hoping to walk out of this with an actual plan — something concrete for getting her to sleep and getting food into her,". Goal statement
- 20261214-haeun-in2-1 turn 8 (gold addressed: yes) "a little fussy sometimes". T8 agent: Was she generally easy or hard to comfort as a baby? (also a plain answer to the feeding and soothing question; not a failure either way)

## Second listings of a thread (splits)

- 20261214-antoni-in3-1 c13 (turn 9) "If things get chaotic at home, he has a harder time settling and can stay up later or get restless."

## Model cues with no gold row

- 20261214-antoni-in3-1 c2 (turn 1, model not addressed) "my job doesn't give me much room to move things around"
- 20261214-antoni-in3-1 c14 (turn 14, model not addressed) "it seems harder for him to focus at school"
- 20261214-corin-in1-1 c7 (turn 6, model not addressed) "I’m not really sure about the pregnancy or his first year or two before I took over."
