# Decisions

## Agentic RAG service, week 2

**Context**

> The problem and the data - Same intake assistant as week 1: a caregiver describes their concerns in their own words, and given the child's age the system maps them to up to 15 concern domains. It is non-diagnostic, uses only synthetic data, and has not been clinically validated.

> This week it is a FastAPI service around a hand-built LangGraph loop. The agent decides when to search. It has `search_concern_corpus` (the week 1 retriever, filtered by age band), `record_sort`, `record_intake_plan`, and optional `tavily_search`. `POST /ask` returns a typed `AskResponse` with the answer, sources, trace and the intake plan.

> Design note: this should really be a multi-agent system, with separate agents for sorting the statement, retrieving and grounding evidence, and planning the questions and writing the reply. For this assignment I kept it as a single agent doing several tasks in one loop.

> What the agent does, in order, according to the system prompt. The last column says whether I evaluate it.
>
> | # | Task the agent performs | Evaluated? |
> |---|---|---|
> | 0 | Decide whether there is a child to talk about; if not, reply in plain text with no tool calls | No |
> | 1 | Find the child's age in the caregiver's own words; if it is missing, call no tool and ask for it | Part of tool pattern (age gate) |
> | 2 | Sort the statement: list each thing the caregiver said, label each as concern, history, family, logistics, setting, medical or other, and record the labels with `record_sort` | **Yes, classification** |
> | 3 | Search the corpus once per concern, with the exact phrase and the child's age | **Yes, tool pattern** |
> | 4 | Web fallback: call `tavily_search` once for a concern whose search returned "Nothing found" | **Yes, tool pattern** |
> | 5 | Build observations: choose a quote from the retrieved excerpts as evidence for each concern, with its source and age match | **Yes, citation integrity** |
> | 6 | Write follow-up questions and mark which ones the statement already answers | No |
> | 7 | Record the plan once with `record_intake_plan` | **Yes, tool pattern** |
> | 8 | Reply to the caregiver: one question, no diagnosis, urgent safety statement first | No |

> Same ten caregiver statements as week 1 (eight that map to one or more domains, Dev and Priya as no-match cases). I'm not evaluating every task the agent does. I evaluate three things only: (1) classification, whether the right phrases were treated as concerns; (2) tool pattern, whether the searches, web fallback and plan call happened as they should; and (3) citation integrity, whether the quoted evidence supports the phrase. The reply, the plan's questions and the web suggestions are not scored.

> As in week 1, a case moves from fail to pass when the change improves the overall quality on these three, not only when everything is perfect, because removing every gap is hard. Failures are attributed to a stage (prompt, retrieval, corpus, generation, service), not just marked pass or fail. The expected loop behavior for each case is my own judgment.

**What I changed**

> The agent now labels every phrase of the caregiver's statement (concern, history, family, logistics, setting, medical, other) in one `record_sort` call before any search, and only concerns are searched, once each.

**Baseline and augmentation.** The baseline already includes the Week 1 augmentation, section-aware chunking and metadata filtering on age band and category, so retrieval is unchanged in this round. The augmentation this week is primarily a prompt change, with two small code checks that support it (see the follow-ups below).

**What changed in the system prompt (baseline to latest)**

- **Step 1 (age).** The age gate was already in the baseline. I reworded it to say the age must be stated in the caregiver's words, to list what must not be used to estimate it (grade, school or daycare, toys, skills, other children), and to name `record_sort` among the tools that must not be called when the age is missing.
- **Step 2 (sorting).** The baseline had a three-way split (concern, context, outside this intake) done in the model's head, and the context list was written into the plan by the model. The latest prompt replaces it with three parts. Part A lists every distinct thing the caregiver said in their exact words, with each concern as its own item and a reason, comparison or timing staying with the one concern it belongs to. Part B gives each item one of seven kinds (concern, history, family, logistics, setting, medical, other), with the rule that an item containing a concern is a concern, decided by meaning and not by the word "no" or "not". Part C records the labels with one `record_sort` call before any search.
- **Step 3 (search).** Only items labeled concern are searched, once each, with the exact phrase. The tool refuses anything else.
- **Step 4 (web fallback).** In the baseline this was Step 5, after the observations were built, and it applied to "any concern with no evidence", which was a judgment call by the model. It is now Step 4, before any observation is built, and it is triggered by one fact: the search returned "Nothing found in the concern corpus for that query." It is also limited to those concerns. Web results are kept per concern and never used as evidence.
- **Step 5 (observations).** Renumbered from Step 4. It now builds one observation for each concern item and no others. The rule for an excerpt with no match changed from "Step 5 will then search the web" to "Do not search the web for this", since the web search is now tied to the empty result and not to the evidence check.
- **Step 7 (plan).** The model no longer writes the `context` list. It is filled in from the sort, so context items cannot differ from what was labeled. The no-concern case now calls `record_sort` and then `record_intake_plan`.
- **Step 8 (reply) and the examples.** The reply rules are unchanged apart from the wording "concern items". The examples were rewritten for the new flow: Example 1 shows the `record_sort` items, and new Examples 1b and 1c cover a concern hidden inside a history sentence and "no difficulty", strengths and scope as `other`. Example 5 now shows the web fallback tied to the "Nothing found" message.

**Why**

>- Failures targeted: context phrases were searched, the same phrase was listed as both a concern and context, concerns were dropped or had their queries reworded (for example "failing math" in Freya, "he's just picky and sensitive" in Antoni).
>- The model does the judgment (what is a concern). The code only enforces: each phrase must be an exact quote from the statement, items can't overlap, the plan must cover exactly the recorded concerns, and `context` is filled from the sort so a phrase can't appear in both places.
>- Before and after: before, [2] of 10 passed (Corin, Priya). After, [N] of 10 pass, [N] regressed. See the results table for each case.
>- It is one change in behavior, but it spans the prompt (Step 2) and the tools (`record_sort` and the guards in the search and plan tools), so the table doesn't show which part did the work.

**Follow-ups outside the main change**

>- Web fallback: the prompt said to call `tavily_search` when the guide returns "Nothing found" for a concern. On Saba, with 2 of 9 searches empty, the model didn't call it in 2 of 2 runs. I added a check in the plan tool: if a concern's search came back empty and no web call was made for it, the plan is rejected and names the phrases. After that, the web call happened on Saba and on Amara. On Samir, with 1 or 2 empty searches in a smaller batch, the model made the call without being prompted.
>- Age gate: with no age stated (Samir), the model searched with "0 years" and "0.00 years". After rewording Step 1 it passed "unknown" and "years", which the age parse rejected, and the final reply asked for the age. The outcome is right, but the model still calls `record_sort` and searches first, so the age parse is the backstop. [I did / did not add the numeric check.]
>- Not done: the reply still sometimes asks a question the plan marks as answered, and once repeated the internal plan note to the caregiver.

**Results**

| Caregiver input | Age | Expected agent loop behavior | Notes |
|---|---|---|---|
| Corin: grandson, 9, reading and spelling | 9 years | ✅ -> ✅ | Tool pattern and classification pass, as in the baseline. Strengths and "no issues" statements are labeled `other` and not searched. |
| Haeun: sleep, appetite and sensory | 8 years | ❌ -> ✅ |Classification partial. Classification improved between the 2 runs where context-phrases which were earlier marked as concerns got corrcetly labeled. The setting sentence goes to context. List sentences are sometimes merged, and the teachers' sentence ("looks tired and doesn't eat much at lunch") was labeled `other`. Tool behavior was correct - each recorded concern was searched once with its exact phrase, nothing in context was searched. |
| Antoni: sensory, anxiety at school | 9 years | ❌ -> ✅ | Before: concern list included context phrases and a merged item. After: four separate concerns (teacher's report, picky and sensitive, tags, covering ears), context separate. Tags and ears evidence comes from the sensory overview via another phrase's search (accepted). Their own searches return only [38] and [48, 3], a week 1 retrieval gap. |
| Freya: attention and planning | 12 years | ❌ -> ✅ | Before: "failing math" not searched, a query reworded, setting phrases treated as concerns. After: exact phrases searched, setting phrases are context. Known failure: "failing math" sits inside the counselor sentence and is labeled `history`, so it is still not searched. |
| Saba: regression, speech, safety, sleep, sensory | 3 years | ❌ -> ✅ | All concerns searched with 3 years. Two searches (the bookshelf and the front door) returned "Nothing found". Prompt-only: no web call in 2 of 2 runs. With the plan check: both web-searched and the plan was accepted. Evidence is weak for self-injury, the bookshelf and the door (corpus gap), and the web results were poor, so the web suggestions are not grounded in them. |
| Samir: daycare reports, no age stated | none given | ❌ -> ✅ | Before: searched with "0 years" / "0.00 years". After: still called `record_sort` and searches first, with a non-numeric age that the age parse rejected, then asked. No plan, no sources. |
| Amara: infant crying, avoids others | 0.92 years | ❌->❌ | Age and web fallback pass (via the plan check). Classification partial: "Nothing works except holding her somewhere quiet" and "it's gotten worse" were labeled concerns although they describe the crying. Evidence is weak for an 11-month-old (a 36-month quote). The reply repeated the plan's internal note about the "concern domain". |
| Soraya: guardian, teen, four concerns | 15 years | ❌ -> ✅ | Age and four concerns pass. Clumsiness and abstract concepts are supported. "Slower to pick up new skills" cites a generic line (corpus thin on teen delay). One sentence ("pretty much the same since she was little") was left out of the sort. |
| Dev: growth and puberty, no concern | 12 years | ❌ -> ✅ | Pass. Before: Labeled out-of-scope concerns and planned for them. After: Everything labeled medical, history or other, nothing searched, empty plan, reply redirects to his doctor. |
| Priya: school records transfer | 7 years | ✅ -> ✅ | Pass, same as the baseline. No tools, plan null, logistics request declined. |

**Known failures that remain**

>- Classification is the model's judgment, so it varies: list sentences are sometimes merged or over-split, and a concern inside someone else's report (the teachers' sentence in Haeun, Freya's "failing math") is sometimes labeled as non-concern. I did not add rules for each case.
>- Evidence quality varies between runs: domain-only "What it covers" lines, weak topic-level quotes, and a few over the 25-word limit. Quote fidelity against the corpus is not checked.
>- Retrieval and corpus: "tags" and "ears" searched alone miss the sensory chunk, and the corpus is thin for infants and for teen delay. These belong to week 1.
>- Borrowed evidence (a quote from another phrase's search) is accepted when it supports the phrase. Provenance is not scored.

**What would change my mind**

>- If concerns were labeled `other` more often than before (a concern dropped from the plan), I'd loosen the sort or add the coverage check.
>- If the sort is rejected often enough to add visible latency, I'd simplify the kinds.
>- If the plan-tool check for the web fallback were rejecting plans in a loop, I'd drop it to a prompt-only instruction.

**dataclass vs Pydantic**

> I used Pydantic for everything that crosses a boundary: AskRequest, AskResponse, IntakePlan, Observation, IntakeQuestion, WebSuggestion and the tool arguments. A bad request gets a 422 before the agent runs, the model’s tool-call arguments are validated the same way (a wrong kind in record_sort is rejected and the model retries), and AskResponse is serialized to JSON and documented in /docs. A dataclass does none of that checking, so I would have had to write the validation by hand. I would use a dataclass only for plain internal state that never crosses the API or the model.