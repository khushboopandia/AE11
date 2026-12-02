"""The API contract, in Pydantic — extended for the pediatric intake agent.

The four original models (AskRequest, Source, TraceStep, AskResponse) keep their existing
fields, so anything that already reads them still works. What is new:

  - ConcernDomain / AgeMatch: the allowed values, as Literal types, so a made-up domain id
    fails validation instead of reaching the frontend.
  - Observation, IntakeQuestion, WebSuggestion, ContextItem, IntakePlan: the structure the agent's JSON
    reply is parsed into.
  - AskResponse.plan: the intake plan, or None when there was no intake to do.

How the pieces get filled: the agent records its plan by calling a `record_intake_plan` tool
whose argument schema is IntakePlan (so a bad domain id is rejected at the tool, and the model
can retry). `answer_question` reads the plan from that tool call's arguments, and takes
`answer` from the last AI message, which is what the caregiver reads.
"""

from typing import Literal

from pydantic import BaseModel, Field

# The 15 concern domains, exactly as in the corpus headers.
ConcernDomain = Literal[
    "attention_executive",
    "learning_academic",
    "speech_language",
    "social_communication",
    "repetitive_restricted",
    "sensory_processing",
    "motor_coordination",
    "adaptive_daily_living",
    "memory_processing",
    "emotional_mood",
    "behavioral_regulation",
    "sleep",
    "skill_regression",
    "global_delay",
    "visuospatial_nonverbal",
]

# A caregiver phrase that sounds like a concern but cannot be placed is "unknown".
DomainOrUnknown = ConcernDomain | Literal["unknown"]

# "" when there is no corpus evidence for the phrase.
AgeMatch = Literal["yes", "no", "all ages", ""]

# What kind of non-concern item a caregiver phrase is. Used for things recorded for the
# clinician that are not symptoms the agent searches for.
ContextKind = Literal["history", "family", "logistics", "setting", "medical", "other"]
SortKind = Literal["concern", "history", "family", "logistics", "setting", "medical", "other"]

class SortItem(BaseModel):
    caregiver_phrase: str = Field(..., description="Exact words from the caregiver's statement.")
    kind: SortKind = Field(..., description="concern, history, family, logistics, setting, medical, or other.")

class SortInput(BaseModel):
    items: list[SortItem] = Field(..., description="Every distinct thing the caregiver said, each once, with one kind.")

class AskRequest(BaseModel):
    """What a client POSTs to /ask."""

    question: str = Field(..., min_length=1, description="The caregiver's statement about their concerns.")
    #age_years: float = Field(..., ge=0, le=25, description="The child's age in years (for example 0.5 for six months).")
    #k: int = Field(5, ge=1, le=10, description="Max chunks the retriever may return per search.")


class Source(BaseModel):
    """One retrieved chunk the answer was grounded in — Week 1's `Hit`, across the wire."""

    chunk_id: int = Field(..., description="Which chunk, so the answer is traceable.")
    score: float = Field(..., description="Similarity score for this chunk.")
    preview: str = Field(..., description="First ~160 characters of the chunk text.")


class TraceStep(BaseModel):
    """One step the agent took — a node that fired and what happened there."""

    node: str = Field(..., description='Graph node, e.g. "agent" or "tools".')
    detail: str = Field(..., description="What happened: a tool call, a tool result, or the final answer.")


class Observation(BaseModel):
    """One thing the caregiver said, the corpus evidence for it, and the domains it may point to."""

    caregiver_phrase: str = Field(..., description="Exact words from the caregiver's statement.")
    evidence: str = Field("", description="Exact quote (under 25 words) from a retrieved excerpt; empty if none.")
    source: str = Field("", description="Header line of the excerpt the evidence came from; empty if none.")
    age_match: AgeMatch = Field("", description="Whether that excerpt's age band fits the child.")
    possible_domains: list[DomainOrUnknown] = Field(
        default_factory=list,
        description="Guessed domains, plus the evidence's own category if different. ['unknown'] if unplaced.",
    )


class IntakeQuestion(BaseModel):
    """A follow-up question, with the answer if the statement already gave one."""

    question: str = Field(..., description="The question for the caregiver, in plain language.")
    related_domains: list[ConcernDomain] = Field(
        default_factory=list,
        description="Domains the question relates to; more than one for a disambiguating question.",
    )
    answer_from_statement: str = Field("", description="Answer already stated by the caregiver; empty if open.")
    answer_phrase: str = Field("", description="Exact words from the statement that give that answer.")


class WebSuggestion(BaseModel):
    """Fallback for a phrase the corpus could not cover. Kept apart from corpus evidence."""

    caregiver_phrase: str = Field(..., description="Exact words from the caregiver's statement.")
    possible_domains: list[ConcernDomain] = Field(default_factory=list)
    suggested_questions: list[str] = Field(default_factory=list)

class ContextItem(BaseModel):
    """Something the caregiver said that is not a searchable concern: recorded for the clinician."""

    caregiver_phrase: str = Field(..., description="Exact words from the caregiver's statement.")
    kind: ContextKind = Field(..., description="history, family, logistics, setting, medical, or other.")

class IntakePlan(BaseModel):
    """The first-round intake plan. Empty lists mean there was no intake to do."""

    observations: list[Observation] = Field(default_factory=list)
    questions: list[IntakeQuestion] = Field(default_factory=list)
    web_suggestions: list[WebSuggestion] = Field(default_factory=list)
    context: list[ContextItem] = Field(
        default_factory=list,
        description="Filled in automatically; leave empty",
    )
    note: str = Field("", description="Short note for the record; empty if none.")


class AskResponse(BaseModel):
    """What /ask returns. One validated object built from the agent's messages."""

    answer: str = Field(..., description="The agent's last message: what the caregiver reads.")
    used_retrieval: bool = Field(..., description="Did the agent call the search tool?")
    sources: list[Source] = Field(default_factory=list, description="Chunks the agent retrieved.")
    trace: list[TraceStep] = Field(default_factory=list, description="The path the agent took.")
    plan: IntakePlan | None = Field(
        None, description="The plan from the agent's record_intake_plan call; None if it made none."
    )