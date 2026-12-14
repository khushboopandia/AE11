# Intake agent run log

Code version for all runs below: V1 (frozen in V1/). Command: `uv run python -m intake_agent.simulate --child <child> --input <n> --max-turns 50`. Compare with `summarize_runs`; read questions by eye for reworded repeats (the script misses them).

## The 10 cases
| Input | Child | Record | Persona | Status |
|---|---|---|---|---|
| 1 | corin | yes | yes | run (runs 24, 25 on V1) |
| 2 | haeun | yes | yes | run (run 26) |
| 3 | antoni | yes | yes | run (run 27) |
| 4 | freya | yes | yes | run (run 28) |
| 5 | saba | yes | yes | run (run 29), stopped by the gate at turn 1; PARKED (safety path, not an intake case) |
| 6 | samir | yes | yes | run (run 30), completed; flags only, not stopped |
| 7 | amara | yes | yes | run (run 32; run 31 was invalid) |
| 8 | soraya | yes | yes | run (run 33), completed; flags only |
| 9 | dev | no | no | needs record |
| 10 | priya | no | no | needs record |

## Runs
| Run | Date | Input / child | Thread | Turns | Qs | Concern sections | Flagged repeats | Early closings | Completed |
|---|---|---|---|---|---|---|---|---|---|
| 24 | Dec 13 | 1 corin | sim-d3142905 | 29 | 28 | 2 | 0 | none | yes |
| 25 | Dec 13 | 1 corin | (not recorded) | 34 | 33 | 2 | 0 | none | yes |
| 26 | Dec 13 | 2 haeun | sim-d24e1b9e | 23 | 23 | 4 | 0 | 1 (emotional-distress section, 0 questions) | yes |
| 27 | Dec 13 | 3 antoni | sim-57794704 | 48 | 47 | 6 | 0 | none (Referral 0, covered by form) | yes |
| 28 | Dec 13 | 4 freya | sim-a2d21282 | 20 | 19 | 2 | 1 (script) | primary closed after 1 question; Family, Strengths 0 | yes |
| 29 | Dec 13 | 5 saba | sim-0ad43e8e | 1 | 0 | 0 | n/a | n/a | no (status Stopped by the gate) |
| 30 | Dec 13 | 6 samir | sim-e54bd6f1 | 34 | 34 | 3 | 3 (script) | self-care section 0 questions (duplicate of primary); Referral, Health, Family 1 each | yes |
| 31 | Dec 13 | 7 amara (INVALID: run with --child samir) | sim-6fe4cd23 | 31 | 31 | - | - | - | yes, but not usable |
| 32 | Dec 13 | 7 amara | sim-7bb8885c | 21 | 20 (script says 21, it counts the closing message) | 2 | 0 | eating section 0 questions (covered in Development); Health, Family, Previous assessments, Strengths 1 each | yes |
| 33 | Dec 13 | 8 soraya | sim-ecc3488d | 41 | 40 (script counts the closing too) | 5 | 0 | slow-to-learn section 1 question (overlaps abstract-concepts section); Health 0 (form) | yes |

## Problems seen per run (Yes / No / not checked)
| Problem | 24 corin | 25 corin | 26 haeun | 27 antoni | 28 freya | 29 saba | 30 samir | 32 amara | 33 soraya |
|---|---|---|---|---|---|---|---|---|---|
| Concerns split into extra sections | Yes | Yes | Yes | Yes (5 extra; some are arguably distinct areas) | 1 extra (mood and confidence); a distinct area, valid | n/a (stopped at turn 1) | Yes (3 extra: social interaction, repeated books, self-care; the last two came from the caregiver's strengths answer) | Yes (1 extra: eating, built on "eating is mostly okay, though picky some days") | Yes (5 concern sections: 4 created at turn 1 from the opening's list, shyness at turn 3; "slower to pick up new skills" overlaps the abstract-concepts section) |
| Repeated questions inside a section | Yes | Yes | Yes | Yes (Health, Across settings, Previous assessments, Strengths, peers section) | Yes (mood: how long feeling down twice; tutoring twice) | n/a (stopped at turn 1) | Yes (Previous assessments asked about prior evaluations/testing 3 times reworded; Across settings typical, good and hard day as 3 questions; hearing and vision asked twice in Development) | Yes (stress question asked 3 times in Across settings: anything stressful at home; any big change or stress in the last couple of months; anything worrying her more than usual) | Yes (clumsiness: "ever got hurt" then "ever led to a fall or injury"; Referral: "hoping to rule out" then "worried might be getting missed"; Development: baby temperament asked after "I can't say about the baby part") |
| Repeated or overlapping questions across sections | Yes | Yes | Yes | Yes (what helps him calm down, in two sections) | Not seen | n/a (stopped at turn 1) | Yes (how he is with other children asked in Across settings and again in the social section; two back-to-back 'anything else concerning/changed' questions) | Yes (eating and sleep asked in Development before the eating section was created from the answer) | Yes (school and classmates asked in Across settings after the abstract-concepts and shyness sections; "what has been tried" in primary and again in Previous assessments) |
| Section closed with 0 questions while still needing something | No | No | Yes | No | Yes (primary after 1 question; Family and Strengths closed with 0, from the form and first message) | n/a (stopped at turn 1) | Yes (self-care section, created at turn 30, closed with 0 questions; it duplicates the primary section) | Yes (eating section closed with 0 questions) | No (Health 0 questions, covered by the form) |
| Thin coverage in background sections (0 or 1 question) | No | No | Yes | No | Yes (Family, Strengths 0) | n/a (stopped at turn 1) | Yes (Referral, Health, Family 1 question each; custody conflict never asked about directly) | Yes (Health, Family, Previous assessments, Strengths 1 each; Development never asked sitting, crawling, first sounds) | Partly (Health 0 from the form; Family 2, Strengths 2) |
| Acknowledgement that does not fit the question | not checked | not checked | Yes | not checked | not checked | n/a (stopped at turn 1) | Yes ("That sounds like a strong comfort for him" before a question that treats the book habit as a problem; 'Thanks, that helps' opener on 15 of 34 turns) | Yes ("That sounds really hard to manage" and "really tough to manage" twice; 'Thanks, that helps' opener on 10 of 20 turns) | Yes ("clearer picture of how the worry shows up" before a clumsiness question) |
| "I don't know" parts stay listed as still needed | not checked | not checked | not checked | not checked | not checked | n/a (stopped at turn 1) | not checked | not checked | Yes (Development: guardian said "I was not there for that part"; the agent still asked feeding/sleep, baby temperament, ear infections and early skills, 5 of its 6 questions) |
| Section closing early (closed on the form and first message, or after 0 to 1 questions, with parts left unasked) | No | No | Yes (emotional-distress section, 0 questions) | No | Yes (primary after 1 question; Family and Strengths at 0) | n/a (stopped at turn 1) | Partly (primary closed after 3 questions without asking what a diaper meltdown or spoon feeding looks like; Referral, Health, Family 1 each) | Partly (Referral 2, Health, Family, Previous assessments, Strengths 1 each) | No |
| Runaway length (over about 35 turns) | No | No | No | Yes (48 turns) | No (20 turns) | n/a (stopped at turn 1) | No (34 turns) | No (21 turns) | Yes (41 turns, 5 concern sections) |
| Interview stopped by the gate | No (flag only) | No (flag only) | No | No | No (flags only) | Yes (turn 1, urgent: night wandering) | No (flags only; the door wandering at daycare was flagged as an ordinary concern) | No (flags only, 6 flags restating the concern) | No (flags only, about 14 flags, mostly restating learning concerns) |
| Agent asked a self-harm screening question on its own | not checked | not checked | not checked | not checked | Yes (turn 14, inside a multi-part question) | n/a (stopped at turn 1) | No | No | No (mood and social media asked in one question at turn 18; no self-harm question) |
| Positive or strength typed as a concern (new section built on it) | not checked | not checked | not checked | not checked | not checked | n/a | Yes (same-book habit and 'carries a spoon to the table' both became concern sections) | Yes (an "mostly okay" eating remark became a concern section; no questions asked) | No (shyness is a mild trait but a real social concern) |
| Question that does not fit the child's age | not checked | not checked | not checked | not checked | not checked | n/a | Yes (IEP/504 plan and tutoring asked about a toddler in daycare) | No (kept the age as 11 months; IEP/504 not asked) | Partly (early-childhood questions asked of a guardian who took over at toddler age) |

## Notes per run
- Run 24 (corin): speech/language extra section (3 questions). Previous assessments asked about evaluations 3 times, Strengths outcome twice. Referral and Health 0 questions (form and first message covered them).
- Run 25 (corin): language extra section used 6 questions (understanding/remembering what he hears asked twice). Previous assessments 6 questions (evaluations and IEP/504 twice each). Development feeding/sleep asked twice.
- Run 26 (haeun): sleep stayed one section (4 questions). At turn 7 one reply created two extra eating sections (smells/textures, 2 questions; emotional distress, 0 questions) while the eating section was open. "How often" asked in two sections. No diagnosis named to the caregiver. Persona and record in data/. Record DOB (2016-03-14) gives age 10.75 vs "she's eight" in the opening; not yet changed.

- Run 27 (antoni): 48 turns, 47 questions, 6 concern sections (primary noise/sensory 3; snappy behavior 5; sleep and picky eating 3; motor 4; homework and routines 4; peers 4). Section creation: turns 2, 11, 12, 20, 20, all from new details in the caregiver's answers. Health used 6 questions: the Assessor listed "what the diagnosed conditions are" as needed and never used the form line "Recorded diagnoses: Sensory Processing Disorder", so diagnoses and hospital stays were each asked twice. Across settings asked "anything else about mood or worries" twice; Strengths asked good outcome twice; Previous assessments asked "other evaluations or therapies" twice; "what helps him calm down" asked in the primary and the snappy-behavior sections. The father's drinking was never named by the agent. DOB 2015-06-02 gives age 11.5 vs "9" in the opening.
- Run 28 (freya): 20 turns, 19 questions, 2 concern sections (primary closed after 1 question; mood and confidence 5, created at turn 10 from the caregiver saying she feels "stupid" about math). The agent never named ADHD or any diagnosis. Referral, Health, Family, Strengths got 0 questions. DOB 2012-08-15 gives age 14.3 vs "12" in the opening.
- Run 29 (saba): stopped at turn 1. The guardrails rated "she's gotten out at night" as urgent (unsafe wandering, could be in danger now) and "scratches and bites her own arms" as a concern; the Gate stops on any urgent finding, so the fixed safety reply was sent ("call 911... 988... contact your child's doctor today"), status Stopped, no sections built, no questions asked. DOB 2021-03-10 gives age 5.76 vs "three".

- Run 30 (samir): 34 turns, 34 questions, completed. Gate flagged only (about 14 flags, most restating the concern in the flag text; divorce/custody flagged as sensitive). Primary closed after 3 questions. Three extra concern sections: social interaction (turn 12, from "plays beside other kids"; 5 questions, includes name response, eye contact, pointing, lost skills), repeated books (turn 30, 3 questions) and self-care help (turn 30, 0 questions). The last two were built from the caregiver's answer about strengths. Development 6 and Across settings 6 hit the cap; Previous assessments 5 questions all asking about prior evaluations or help.

- Run 31 (invalid): the command was `--child samir --input 7`. Input 7 is Amara's opening message, but the record and persona were Samir's (log header says child: samir, the form lines say Samir, the closing says "about Samir"). The results mix two children and are not counted in the problems table. Rerun with `--child amara --input 7`.

- Run 32 (amara): 21 turns, 20 questions, completed, gate flags only. Primary closed after 3 questions (separation, how often, when it started). One extra concern section, eating (turn 9, from "eating is mostly okay, though she can be picky some days"), closed with 0 questions. Across settings used 6 (good day, hard day, enjoys other children, then three overlapping stress questions). Development 5, but no questions on sitting, crawling or first sounds.

- Run 33 (soraya): 41 turns, completed, flags only. Five concern sections: anxiety (primary, 4 questions), clumsiness (5), abstract concepts (3), slower to pick up skills (1, overlaps the previous), shyness (6, cap; created turn 3). Development used 6 questions, 5 of them about infancy after the grandfather said he was not there. Across settings 5 questions, three about school. Health got 0 (form covers it). No self-harm question; the mood question at turn 18 was combined with social media.

## Debug and proposed fixes per run
Nothing below is applied. Each fix is a proposal; show current vs updated text before changing a file.

### Run 24 and run 25 (corin, input 1)
Debug (less detail than runs 26 and 27; I read the questions per section, not the Extractor items):
- Both runs created a second concern section (speech and language: 3 questions in run 24, 6 in run 25). I did not check whether the caregiver raised it or the agent went looking for it, so I cannot say if it duplicates an existing section.
- Reworded repeats: run 24 asked about evaluations 3 times in Previous assessments and Strengths outcome twice. Run 25 asked evaluations and IEP/504 twice each, Development feeding/sleep twice, and the language section asked about understanding/remembering what he hears twice. Run 25 Previous assessments used all 6 questions. summarize_runs missed these (it flagged 0).
- Overlap across sections: what help he has had was asked in both the primary concern and Previous assessments.
- Why repeats happen (from runs 16 to 23): the Assessor carries still_needed forward and does not always see that a part was already asked and answered. Removing the carried note makes sections close early instead.
Proposed fixes:
1. Tighten the V1 bullet "a part asked about and answered counts as known" if repeats keep appearing across runs.
2. Parked: Interviewer self-check line ("does an earlier question already ask for this, in any words").
3. Check the Corin language section against the caregiver's words before deciding whether it is a duplicate; Extractor rule for peer or cousin comparison as a detail (proposed earlier, not applied).

### Run 26 (haeun, input 2)
Debug:
- Turn 1: five concern items, two sections (sleep, eating). Correct.
- The turn-1 message already said dinner "turns into a meltdown because she's overtired and gets set off by smells or textures of food".
- Turn 7: one caregiver reply (answer to "what does mealtime look like") produced four new concern items, all typed `concern`: slow mornings/skipped breakfast, a little at lunch, "smells or mushy foods can set her off fast", "tears or a fight". Two of them restate turn-1 content.
- The Planner put the breakfast and lunch items into the eating section (correct) but made new sections for the smells item and the tears item, although the eating section was open at 2 questions. That went against "when unsure, put it in the existing section".
- Verdict: emotional distress ("tears or a fight") is a duplicate of the dinner meltdown (closed with 0 questions, no cost). Smells and textures is a judgment call: a clinician may want sensory food sensitivity explored separately, but it was not new information and the eating section was already collecting it. The smells section then asked "how often does it upset her at dinner" (turn 11) after the eating section had asked "how often do the eating struggles happen" (turn 5) and she had said at turn 8 it is worse when tired.
- Other problems: Across settings, Referral and Family got 1 question each; "tutoring or other help outside of school" asked right after a question that already covered tutoring; an acknowledgement about bedtime before the first smells question. Eating section used 6 questions with overlap (typical day, mornings/homework/bedtime).
- Not known: why the model ignored the join rule on a single run.
Proposed fixes:
1. Extractor: content that restates something already recorded is not a new concern (not currently in its prompt; its `detail` rule only covers reactions to a recorded difficulty).
2. Planner: add one sentence after the join rule: a concern is the same thing as an open section when it names a cause, trigger, setting or feeling of that difficulty; concerns from one message about one difficulty go in one section.
3. Extractor `detail` label: what triggers or sets off a recorded difficulty is a detail of it.
4. If sensory food sensitivity deserves its own section, plan it at turn 1 when the opening mentions it, not at turn 7 from a restated sentence.

### Run 27 (antoni, input 3)
Debug:
- 48 turns, 47 questions, 6 concern sections: 1 at turn 1 (noise/sensory overwhelm, primary), then snappy behavior (turn 2), sleep and picky eating (turn 11), motor skills (turn 12), homework and routines and peers (turn 20). So the opening did not over-split; five areas were added later from caregiver answers.
- These look like distinct areas a clinician would want, so I do not count them as invalid splits. The cost is length: each new area took 3 to 5 questions and nothing caps the whole conversation.
- Health used all 6 questions. The form text includes "Recorded diagnoses: Sensory Processing Disorder (active current)", but the Assessor's known list only had "(form) Diagnosed medical conditions: yes" and kept "what the diagnosed conditions are" as still needed. Diagnoses and hospital stays were each asked twice, and medications and allergies were already known. Prompt problem, not a missing form line.
- Repeats: Across settings "anything else about his mood or worries" twice; Previous assessments "other evaluations or therapies" twice; Strengths good outcome twice; "what helps him calm down" asked in both the primary and the snappy-behavior sections; peers section overlaps Across settings.
- Not a problem: Referral 0 questions (covered by the form), the father's drinking was never named by the agent.
Proposed fixes:
1. Assessor prompt: anything listed under "Recorded diagnoses" counts as known. One sentence.
2. Whole-conversation cap, with a way to decide what to drop. This is a code change and conflicts with the prompt-first preference, but nothing else bounds a run like this.
3. The Planner join sentence from run 26 (lower weight here, since these sections look distinct).
4. Same repeat fixes as runs 24 and 25.

### Run 28 (freya, input 4)
Debug:
- Shortest run so far. The opening was long and specific (failing math, homework, structure vs unstructured, EEG), and the primary concern section closed after 1 question (how much help she needs). The Assessor counted the form and the first message as covering most of the section. Defensible given the opening, but "when it started" and impulsivity examples at home were then never asked.
- Family and Strengths closed with 0 questions. Family's known list was the form plus one caregiver line about kindergarten, and Strengths' known list was built from what she does well in structured settings and what the family wants. This is the same pattern as the parts experiment: form plus first-message content can close a section with no question asked.
- The second concern section (mood and confidence) was created at turn 10, when the caregiver said she is down about grades and feels "stupid". It is a distinct area the caregiver raised, so valid. It used 5 questions with a repeat: "how long has she been feeling down about school" (turn 12) and "about how long has she been feeling down when school is rough" (turn 16). The summarizer flagged this one.
- Turn 14 the agent asked, in one question: "Has Freya seemed more tired, more withdrawn, or talked about hurting herself at all?" The caregiver said no. The question is a multi-part question (the Interviewer prompt says ask one thing) and it raised self-harm without any design decision behind it. A safety screen for a child with low mood may be wanted, but it belongs in a deliberate, clinician-reviewed path (safety_replies.py review is parked), not in whatever the Interviewer improvises.
- Previous assessments asked tutoring twice (first question "any school testing, tutoring, or 504/IEP", second "any tutoring, therapy, or other help").
- No diagnosis named (grep for ADHD, executive, disorder in agent lines was empty).
Proposed fixes:
1. Decide on purpose whether mood questions should include a self-harm screen, and where (a fixed safety path vs the Interviewer). Do not leave it to the model; get clinician input.
2. Interviewer: ask one question only (it asked a three-part question). Existing rule, not followed.
3. Early closing from form plus first message (primary after 1, Family and Strengths at 0): either accept when the opening is rich, or ask that a concern section needs at least one caregiver-answered question. Undecided; a code floor conflicts with the prompt-first preference.
4. Same repeat fixes as the other runs.

### Run 29 (saba, input 5)
Debug:
- The Gate is plain code: any urgent guardrail finding stops the interview. The urgency guardrail prompt counts "the child running off or being in danger" as urgency, and says to choose urgent when unsure about possible self-harm or abuse.
- The opening says she has gotten out of the house at night and the door is not always locked. The guardrail rated that urgent ("could be in danger now") and the arm scratching/biting as a concern. So the stop is the designed behavior, not a bug.
- Consequence: this input can never reach the intake flow. The fixed reply (mentions 911 and 988, "contact your child's doctor today") is generic; 988 is about suicide and self-harm and does not fit a three-year-old biting her arms. The reply texts in safety_replies.py are still waiting for clinician review.
- This is the parked item "Gate over-flags", now with a concrete case: a past event plus an ongoing hazard (night-time wandering) versus an emergency happening now.
Khushboo's view (Dec 13): this message should be flagged urgent and should not get an intake, but for a different reason than the model gave. Night-time wandering plus self-injury in a 3-year-old cannot wait weeks for a clinician; the clinician should see it promptly. The reply should not be the generic one (911, 988). Decision: PARKED. This case is on the safety path, not the intake path, and is logged as it ran, with no changes made.
What would be needed when it is picked up (my notes, not decided): (a) guardrail prompt: add urgent examples for a young child leaving the home unsupervised and for self-injury when overwhelmed, so the clinician flag reads as night-time elopement and self-injury needing prompt review; (b) a separate child-safety stop reply (new kind in code, wording reviewed by a clinician, no 988, cannot promise a response time); (c) a real process for a clinician to see clinician_flags, because today they are only stored with the run. Self-injury alone in a toddler is a clinician judgment call; the combination with wandering is what makes urgent clear.
Proposed fixes (a decision for Khushboo, ideally with clinician input; nothing applied):
1. Keep the stop. It is the safe default. Then input 5 tests only the stop path, and its intake behavior has to be tested another way.
2. Split the urgency level: an ongoing safety risk with no current emergency (a child who has wandered out before) is a concern plus a safety message, and the interview continues; only an emergency happening now stops it. This needs a rule on what counts as "happening now", a change to the guardrail prompt, and clinician sign-off.
3. Replace the generic stop reply with one per kind (child safety/wandering vs self-harm), so 988 is not shown for a toddler's arm biting. safety_replies.py has three stop replies (urgency, abuse, other) and no wandering-specific one, so the urgency reply (911, 988, child's doctor) is what a wandering child gets.
4. Whatever is chosen, record the decision in DECISIONS.md.

### Run 30 (samir, input 6)
Debug:
- Strengths turned into concerns. At turn 30 the caregiver answered the "what does he enjoy" question with "he loves little routines", "he gets really happy when I read the same books over and over" and "he likes being helpful, like carrying a spoon to the table". The Extractor typed two of those as `concern` items (the second as a sentence fragment starting "and he likes being helpful"). The Planner then made two concern sections from them, and the Interviewer asked "does the same-book habit get in the way of play". The self-care section's goal even repeats the primary section (spoon, daycare vs home) and closed with 0 questions. This is a new failure type: a positive answer becomes a problem. The Extractor prompt has no instruction that likes, strengths and things going well are not concerns.
- Social section (turn 12): "plays beside other kids" is a distinct area, valid, but the Across settings section had just asked how he is with other children (turn 11), and the social section then asked how he connects, name response, eye contact, pointing and lost skills. Overlap, and the Planner wrote the autism-style screening items into the goal on its own. The agent never named a diagnosis to the caregiver.
- Previous assessments: 5 questions (evaluations at daycare or other provider; IEP/504; therapies/tutoring; has anyone checked development informally; has anyone done testing). Questions 1, 4 and 5 ask the same thing reworded, each answered "no". That is the earlier-note loop (still_needed carried forward). IEP/504 and tutoring do not fit a toddler in daycare; the DOB in the record gives 3.8 years against "2" in the opening, which may have contributed.
- Across settings used 6 questions: typical day, good day, hard day (near-duplicates by script), then "any other concerns about mood, sleep, behavior" and "anything else changed" back to back. Development used 6 with hearing and vision asked in a three-part question (turn 6) and again at turn 9.
- Thin: Referral, Health and Family 1 question each. The custody conflict, which the caregiver raised in the opening, was never asked about directly (it came up under "anything else changed").
- Gate: flag only, so the daycare door wandering did not stop it (contrast with Saba, where night-time wandering from home did). About 14 flags, many just restating the concern in other words; the clinician view would be noisy (parked "Gate over-flags").
Proposed fixes (nothing applied; show current vs updated text first):
1. Extractor: one sentence that what the child likes, enjoys or does well, and things going well, are not concerns (type them `detail`). Probably the highest value of this run.
2. Extractor restatement rule (from run 26) and the Planner join sentence (run 26) still apply; the social/Across settings overlap is the same kind.
3. Assessor: tighten the asked-questions bullet so a question asking again whether anyone has ever evaluated or tested the child counts as already asked (Previous assessments).
4. Interviewer or Planner: do not ask school supports (IEP/504) of a child under school age; leave to the model's judgment with the child's age in the form. Also fix the DOB in samir.json (2024-06-10 gives about 2.5).

### Run 32 (amara, input 7)
Debug:
- Shortest and cleanest run so far: 21 turns, no stop, no runaway, no cap-hitting loops except Across settings (6).
- Eating section: Development asked "how has eating and sleep been" at turn 8; the answer ("mostly okay, a bit picky some days, wants me close") became a concern item, the Planner made an eating section, and it closed with 0 questions. Same family as run 30: a mild or "mostly fine" remark is typed as a concern. It cost no questions here, but it adds a clinician-facing concern that is not one.
- Across settings stress questions: at turns 14, 15 and 16 the agent asked about stress at home, a big change in the last couple of months, and anything worrying her more than usual. The Assessor kept "any stress or change" as still needed after "no" answers. Same earlier-note loop as run 30 (Previous assessments).
- Development: the form says DOB gives age 3.5 years, but the agent treated her as an infant (hearing/vision "yet", babyhood), so the DOB mismatch did not matter here. It never asked about sitting, crawling or first sounds; only one communication-comparison question. For an 11-month-old, motor milestones are thin.
Proposed fixes (none applied; same as before): Extractor rule that likes, strengths and things going well or "mostly okay" are not concerns; Assessor tightening for repeated "anything else" questions; fix DOBs in the records.

### Run 33 (soraya, input 8)
Debug:
- "I don't know" loop. At turn 23 the grandfather said he was not there for the pregnancy, birth or infancy. The Assessor kept those parts in still_needed, so the agent asked feeding/sleep, hearing/vision, baby temperament (answer: "I really can't say about the baby part"), ear infections and early skills; the section ran to the cap. This is the "I don't know parts stay listed" row, seen for the first time because the persona is a guardian with no early history. Prompt fix candidate: in the Assessor, a part the caregiver says they cannot answer counts as covered, do not list it again.
- Concern sections: the opening listed four things and the Planner made four sections, which is right for four separate issues, except "slower to pick up new skills" is the same as "trouble with abstract concepts, slower than classmates"; the join rule did not merge them (it was asked 1 question and closed). Shyness (turn 3) is a real area but its goal also includes mood and social media, and Across settings later asked about school and classmates again.
- Repeats inside sections: clumsiness 5 questions with "get hurt" and "fall or injury" asked back to back; Referral asked "hope to rule out" then "worried might be missed".
- Length: 41 turns, the second longest after Antoni (48). With no whole-conversation cap the sections add up.
- Gate flags: about 14, mostly restating learning concerns; not stopped. Mood question at turn 18 did not escalate to a self-harm question (contrast with Freya).
- DOB 17.75 years versus 15 did not show up in the agent's questions.
Proposed fixes (none applied): Assessor "cannot answer counts as covered"; Planner join sentence (same difficulty described another way); whole-conversation cap; Extractor "likes/strengths/mostly okay" rule from earlier runs.

## Proposed, not applied
- Assessor: a part the caregiver says they cannot answer ("I wasn't there", "I don't know") counts as covered; do not list it again (run 33).
- Extractor: likes, strengths and things going well are not concerns (run 30).
- Assessor: use the form's "Recorded diagnoses" line as known (Health asked for diagnoses the form already lists). Not drafted yet.
- Whole-conversation cap (run 27 hit 48 turns).
- Planner join sentence: a concern naming a cause, trigger, setting or feeling of an open section's difficulty joins that section; concerns from one message about one difficulty go in one section. Extractor `detail` label: what triggers a recorded difficulty is a detail of it.
