"""Planner node. One node, three steps, run in this order every turn:

  1. build  - make sections for anything new. A section is just a goal: what we want to understand.
  2. assess - the Assessor reads the form and everything said so far and decides, per section, whether we have most of it.
  3. pick   - choose which section to work on next, in interview order (code).

No per-question tracking: an answer to one question can cover several sections, and a caregiver may answer only part of
a question. So the judgment is made on the whole picture, and it does not need to be perfect.
"""
from functools import lru_cache
from typing import Optional

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from .corpus import probe_text
from .extractor import count_turns, last_agent_question
from .llm import get_llm
from .record import format_record
from .state import AgentState, ContextItem, Intake, IntakeSection, QuestionAnswer

# ---------- step 1: build ----------

# The interview, in order (after the pre-intake form is reviewed). People come to talk about their concerns, so those
# go first. The rest follows how clinicians structure a pediatric intake: why the family is here, early history,
# functioning across settings, health and family background, what has been tried, and strengths.
# All concern sections go in the CONCERN_ORDER slot. To change the flow, change the numbers.
CONCERN_ORDER = 0
BACKGROUND_SECTIONS = [
    (1, "Referral: what prompted this evaluation now, who suggested it, and what the caregiver is most worried about or hoping to learn or have ruled out."),
    (2, "Development: pregnancy, birth and early-infancy problems, early milestones (walking, talking, toilet training), early temperament, early feeding and sleep, ear infections, whether hearing and vision have been checked, and how skills compare with same-age children."),
    (4, "Across settings and daily life: how the child is doing at home, at school or child care and with other children, friendships, what a typical good day and a hard day look like, and whether anything else is going on such as mood, worry, sleep or a big stress."),
    (5, "Health: medical conditions, medications, allergies and hospital stays."),
    (6, "Family and home: who lives at home and helps care for the child, whether anyone in the family has had similar difficulties, and any recent changes at home."),
    (7, "Previous assessments and treatment: earlier evaluations, school supports such as an IEP or 504 plan, therapies or tutoring, and what has helped."),
    (8, "Strengths and priorities: what the child loves and feels confident doing, and what a good outcome would look like for the family."),
]

PLAN_PROMPT = """You are the planning step of a pediatric intake interview. Place the caregiver's new concerns into interview sections.

First look at the existing concern sections and the concerns already under each one.
- If a new concern is about the same thing as an existing section (more detail, another example, another way it shows up, how the child reacts to it, how much help he needs with it), put it in that section: set existing_section_id to that section's id and leave what_to_learn empty. When unsure, put it in the existing section. A section should cover a clearly different area of the child's life, not another angle on the same difficulty.
- Only if a new concern is really different and does not belong to any existing section, start a new section. Related new concerns share one new section; unrelated ones get separate sections. Do not over-split.
- what_to_learn (new sections only): one or two sentences on what we want to understand. For a concern this usually means when it started, where it happens and with whom, how often and how much, how it affects daily life, and what has been tried. Add anything specific to this child from the form or the hints.
- Every new concern goes in exactly one place. Use only the concern ids given.
- Set is_primary on the new section about the caregiver's main concern, only if no primary section exists yet.
- Do not diagnose or name conditions."""


class PlannedSection(BaseModel):
    concern_ids: list[str] = Field(description="Ids of the new concerns placed here.")
    existing_section_id: str = Field(default="", description="Id of the existing concern section these concerns belong to. Empty to start a new section.")
    what_to_learn: str = Field(default="", description="For a new section only.")
    is_primary: bool = False


class PlanResult(BaseModel):
    sections: list[PlannedSection] = Field(default_factory=list)


@lru_cache(maxsize=1)
def _plan_llm():
    return get_llm().with_structured_output(PlanResult)


def concerns_to_plan(state: AgentState) -> list[ContextItem]:
    """Concern items that no section covers yet."""
    covered = {cid for i in state.intakes for cid in i.intake_section.context_item_ids}
    return [c for c in state.context_items if c.type == "concern" and c.id not in covered]


def background_intakes() -> list[Intake]:
    return [Intake(intake_section=IntakeSection(what_to_learn=goal, kind="background", order=order)) for order, goal in BACKGROUND_SECTIONS]


def build_plan_message(state: AgentState, todo: list[ContextItem]) -> str:
    obs = {o.context_item_id: o for o in state.observations}
    lines = []
    for c in todo:
        o = obs.get(c.id)
        domains = ", ".join(o.possible_domains) if o else "unknown"
        hints = list(dict.fromkeys(p for e in (o.evidence if o else []) if (p := probe_text(e.text or ""))))[:2]
        lines.append(f'- id={c.id}: "{c.caregiver_phrase}" (possible domains: {domains})' + "".join(f"\n    hint: {h}" for h in hints))
    phrase = {c.id: c.caregiver_phrase for c in state.context_items}
    existing = "\n".join(
        f"- section id={i.intake_section.id} [{'done' if i.intake_section.intake_status == 'Completed' else 'open'}]: {i.intake_section.what_to_learn}\n"
        f"    concerns under it: " + ("; ".join(f'"{phrase[c]}"' for c in i.intake_section.context_item_ids if c in phrase) or "(none)")
        for i in state.intakes if i.intake_section.kind == "concern") or "(none)"
    has_primary = any(i.intake_section.is_primary for i in state.intakes)
    return (f"Pre-intake form:\n{format_record(state.record) if state.record else '(none)'}\n\n"
            f"What the caregiver has said so far:\n{state.caregiver_input_summary or '(nothing yet)'}\n\n"
            f"New concerns to place:\n" + "\n".join(lines) + f"\n\nConcern sections that already exist:\n{existing}\n"
            f"A primary section already exists: {'yes' if has_primary else 'no'}")


def build_sections(planned: PlanResult, todo: list[ContextItem], existing: list[Intake], has_primary: bool) -> tuple[list[Intake], list[Intake]]:
    """Apply the model's placement. Returns (new sections, existing sections that took on new concerns).
    Code checks: known ids only, each concern once, no concern dropped, one primary at most. A concern placed in an
    existing section is added to that section's context_item_ids, which also marks it as covered."""
    valid = {c.id for c in todo}
    by_section = {i.intake_section.id: i for i in existing if i.intake_section.kind == "concern"}
    used: set[str] = set()
    intakes: list[Intake] = []
    joined: dict[str, Intake] = {}
    for ps in planned.sections:
        ids = [i for i in dict.fromkeys(ps.concern_ids) if i in valid and i not in used]
        if not ids:
            continue
        target = by_section.get(ps.existing_section_id) if ps.existing_section_id else None
        if target is not None:
            used.update(ids)
            sec = target.intake_section
            sec.context_item_ids = list(dict.fromkeys(sec.context_item_ids + ids))
            joined[target.id] = target
            continue
        if not ps.what_to_learn.strip():  # no section to join and no goal written: handled by the fallback below
            continue
        used.update(ids)
        primary = ps.is_primary and not has_primary and not any(i.intake_section.is_primary for i in intakes)
        intakes.append(Intake(intake_section=IntakeSection(what_to_learn=ps.what_to_learn, kind="concern", is_primary=primary, order=CONCERN_ORDER, context_item_ids=ids)))
    for c in todo:  # a concern the model left out still gets a section
        if c.id not in used:
            intakes.append(Intake(intake_section=IntakeSection(
                what_to_learn=f'What the caregiver means by "{c.caregiver_phrase}": when it started, where it happens, how often, how it affects daily life, and what has been tried.',
                kind="concern", order=CONCERN_ORDER, context_item_ids=[c.id])))
    if not has_primary and intakes and not any(i.intake_section.is_primary for i in intakes):
        intakes[0].intake_section.is_primary = True
    return intakes, list(joined.values())


def build_step(state: AgentState, intakes: list[Intake]) -> tuple[list[Intake], list[Intake]]:
    """Returns (new Intakes, existing Intakes that took on new concerns). Background sections on the first run,
    concern sections as concerns appear. `intakes` are the planner's working copies of the current sections."""
    new: list[Intake] = []
    joined: list[Intake] = []
    if not state.intakes:
        new += background_intakes()
    todo = concerns_to_plan(state)
    if todo:
        planned = _plan_llm().invoke([SystemMessage(content=PLAN_PROMPT), HumanMessage(content=build_plan_message(state, todo))])
        made, joined = build_sections(planned, todo, intakes, any(i.intake_section.is_primary for i in intakes))
        new += made
    return new, joined

# ---------- step 2: assess ----------

ASSESS_PROMPT = """You are the assessor of intake sections in a pediatric neuropsychological intake. An intake section has specific goals. For each section listed below, your responsibility is to assess how far the goal of the section has been met, based on the pre-intake form and everything the caregiver has told us so far in this intake.

The goal of a section has several parts. Go through the goal part by part. For each section, work out two things, and then decide whether we have enough:

1. already_known: everything we already know about each part, from the form and from what the caregiver has said.
   - Start from your earlier already_known, shown with the section. Keep everything in it, and add what the caregiver has said since, including the answer to the last question. Do not drop an item unless it was wrong.
   - Mark each item (form) or (caregiver) by where it came from, and say when something is known only from the form.
   - State only what the form or the caregiver actually said. Never write what something "suggests" or "implies", and do not guess beyond what was said.
   - Silence is not an answer. If nobody has said anything about a part, leave it out of already_known and list it in still_needed. Never write "none reported", and never mark it (caregiver).
   - A direct answer counts as known, even a brief one.
   - The questions already asked in each section are shown with it. A part the caregiver was asked about and answered, even briefly or with "no", counts as known. Do not list it in still_needed again.
   - "I don't know" counts as known when the caregiver was asked about the part. Write "caregiver does not know" (caregiver).

2. still_needed: with what we already know and the goal in mind, what is still missing for each part. Be careful here. You can always go deeper on any topic, but what we want is a broad understanding, not fine detail. We want a broad, structured, well-paced intake.
   - Start from your earlier still_needed, shown with the section. Check each part in it against the already_known you just wrote, and take out every part that is now known. Do not add new detail to a part that is still listed.
   - A passing mention or a loosely related fact is thin. Leave it out of already_known and list the part here.
   - If the caregiver has already answered a part, even briefly or with "I don't know", do not list it again, however much more detail is possible.

3. enough: for the section as a whole, set it to true when the important and most pertinent parts of the goal are covered. It does not have to be perfect. enough is false whenever still_needed has anything in it.
   - For a section about something the caregiver is worried about, enough is also false when everything known is marked (form), because we also want to hear it from the caregiver.

Do not diagnose."""


class SectionAssessment(BaseModel):
    """Field order matters: the model fills these in order, so it states what is known before judging."""
    section_id: str
    already_known: str = ""
    still_needed: str = ""
    enough: bool


class AssessmentResult(BaseModel):
    sections: list[SectionAssessment] = Field(default_factory=list)


@lru_cache(maxsize=1)
def _assess_llm():
    return get_llm().with_structured_output(AssessmentResult)


def build_assess_message(state: AgentState, sections: list[IntakeSection], intakes: list[Intake] | None = None) -> str:
    asked = {i.intake_section.id: i.q_n_as for i in (intakes or [])}
    said = "\n".join(f'- ({c.type}) {c.caregiver_phrase}' for c in state.context_items) or "(nothing yet)"
    todo = "\n".join(f"- id={s.id}: {s.what_to_learn}"
                     + (f"\n    earlier already_known: {s.already_known}" if s.already_known else "")
                     + (f"\n    earlier still_needed: {s.still_needed}" if s.still_needed else "")
                     + (f"\n    questions already asked in this section: " + " | ".join(q.question for q in asked[s.id]) if asked.get(s.id) else "")
                     for s in sections)
    return (f"Pre-intake form:\n{format_record(state.record) if state.record else '(none)'}\n\n"
            f"Summary so far:\n{state.caregiver_input_summary or '(none yet)'}\n\n"
            f"Last question the interviewer asked: {last_agent_question(state.messages) or '(none)'}\n\n"
            f"Everything the caregiver has said:\n{said}\n\nSections to judge:\n{todo}")


def apply_assessment(intakes: list[Intake], result: AssessmentResult) -> list[Intake]:
    """Update each judged section. Unknown section ids are ignored. Returns the intakes that changed."""
    by_id = {a.section_id: a for a in result.sections}
    changed = []
    for intake in intakes:
        a = by_id.get(intake.intake_section.id)
        if a is None:
            continue
        s = intake.intake_section
        s.already_known = a.already_known.strip()
        s.still_needed = "" if a.enough else a.still_needed.strip()
        s.intake_status = "Completed" if a.enough else s.intake_status
        changed.append(intake)
    return changed


def assess_step(state: AgentState, intakes: list[Intake]) -> list[Intake]:
    open_sections = [i.intake_section for i in intakes if i.intake_section.intake_status != "Completed"]
    if not open_sections:
        return []
    result = _assess_llm().invoke([SystemMessage(content=ASSESS_PROMPT), HumanMessage(content=build_assess_message(state, open_sections, intakes))])
    return apply_assessment(intakes, result)


def log_question(state: AgentState, intakes: list[Intake]) -> Optional[Intake]:
    """Record the question asked last turn on the section it was about."""
    turn = count_turns(state.messages)
    question = last_agent_question(state.messages)
    if not state.current_intake_id or not question or turn < 2:
        return None
    for intake in intakes:
        if intake.id == state.current_intake_id:
            intake.q_n_as.append(QuestionAnswer(question=question, turn=turn - 1))
            return intake
    return None


def update_section_status(intake: Intake) -> None:
    """A section is also done when it has used its turns. Otherwise it is In Progress once it has been asked about."""
    s = intake.intake_section
    if s.intake_status == "Completed":
        return
    if len(intake.q_n_as) >= s.max_turns:
        s.intake_status = "Completed"
    elif intake.q_n_as or s.still_needed:
        s.intake_status = "In Progress"

# ---------- step 3: pick ----------

def pick_next(intakes: list[Intake], current_intake_id: Optional[str]) -> Optional[str]:
    """Stay in the current section until it is done. Otherwise take the next one in interview order
    (the primary concern first among the concerns)."""
    open_intakes = [i for i in intakes if i.intake_section.intake_status != "Completed"]
    if not open_intakes:
        return None
    current = next((i for i in open_intakes if i.id == current_intake_id), None)
    if current:
        return current.id
    # stable sort keeps creation order for ties
    return sorted(open_intakes, key=lambda i: (i.intake_section.order, not i.intake_section.is_primary))[0].id

# ---------- the node ----------

def planner_node(state: AgentState) -> dict:
    """Updates intakes and current_intake_id (and status when nothing is left to ask)."""
    intakes = [i.model_copy(deep=True) for i in state.intakes]  # work on copies so a failed run changes nothing
    changed: dict[str, Intake] = {}

    new, joined = build_step(state, intakes)
    intakes += new
    changed.update({i.id: i for i in new + joined})

    logged = log_question(state, intakes)
    if logged:
        changed[logged.id] = logged
    for i in assess_step(state, intakes):
        changed[i.id] = i
    for i in intakes:
        before = i.intake_section.intake_status
        update_section_status(i)
        if i.intake_section.intake_status != before:
            changed[i.id] = i

    intake_id = pick_next(intakes, state.current_intake_id)
    out: dict = {"intakes": list(changed.values()), "current_intake_id": intake_id}
    if intake_id is None and state.status != "Stopped":
        out["status"] = "Completed"
    return out