import operator
from datetime import date
from typing import Annotated, Literal, Optional
from uuid import uuid4

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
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

# What kind of contextual info a caregiver phrase is.
# "detail" adds timing, frequency, impact, what was tried or who noticed to something already recorded,
# without describing a new thing the child does. Only "concern" items are searched in the corpus.
ContextType = Literal["concern", "detail", "history", "family", "logistics", "setting", "medical", "other"]

# Where a context item came from.
ContextSource = Literal["caregiver", "intake_form"]


# Guardrail checks (run by the Guardrails node) and the Gate's decision.
GuardrailKind = Literal["urgency", "sensitive", "abuse", "other"]
GuardrailLevel = Literal["none", "concern", "urgent"]
GateOutcome = Literal["clear", "flag", "stop"]

CorpusVersion = "symptom_corpus_v0_1"
IntakeSectionStatus = Literal["Yet to start", "In Progress", "Completed"]
IntakeStatus = Literal["Yet to start", "In Progress", "Paused", "Abandoned", "Stopped", "Completed"]


def new_id() -> str:
    """Short unique id for context items, observations, objectives and intakes."""
    return uuid4().hex[:8]


def merge_by_id(existing: list, updates: list) -> list:
    """Reducer: add new items, and replace an existing item when an update has the same id.

    Keeps the original order. Used for lists where an item is updated after it is created
    (e.g. an objective's status, or a context item that gets corrected).
    """
    by_id = {item.id: item for item in existing}
    order = [item.id for item in existing]
    for item in updates:
        if item.id not in by_id:
            order.append(item.id)
        by_id[item.id] = item
    return [by_id[i] for i in order]


class ContextItem(BaseModel):
    """Contextual info extracted from something the caregiver said (or from the pre-intake record)."""
    id: str = Field(default_factory=new_id, description="Stable id other objects point to.")
    caregiver_phrase: str = Field(..., description="Exact words from the caregiver's statement/input.", min_length=1)
    type: ContextType = Field(..., description="Type of Context: concern, detail, history, family, logistics, setting, medical, or other.")
    turn: int = Field(default=0, description="Turn number in which this was said. 0 for the pre-intake record.")
    source: ContextSource = Field(default="caregiver", description="Whether this came from the caregiver in conversation or from the pre-intake form.")

# Evidence per concern type caregiver phrase, attached by the Grounding node.
class Evidence(BaseModel):
    """Evidence extracted from corpus for the caregiver phrases identified contextually as being concerns."""
    chunk_id: int = Field(description="Id of the chunk retrieved.")
    corpus_version: str = Field(default=CorpusVersion, description="Version of the corpus from which the evidence was retrieved.")
    text: Optional[str] = Field(default=None, description="Text of the retrieved chunk. When empty, use chunk id and corpus version to retrieve it.")

# Observations built from the caregiver's inputs so far. Created by Grounding node.
class Observation(BaseModel):
    """One concern the caregiver raised, the corpus evidence for it, and the domains it may point to."""
    id: str = Field(default_factory=new_id, description="Stable id other objects point to.")
    context_item_id: str = Field(..., description="Id of the ContextItem (the concern) this observation is built on.")
    evidence: list[Evidence] = Field(
        default_factory=list,
        description="Chunks that passed the relevance check. Empty means no corpus support (model judgment only).",
    )
    possible_domains: list[DomainOrUnknown] = Field(
        default_factory=list,
        description="Guessed domains, plus the evidence's own category if different. ['unknown'] if unplaced.",
    )

# Set of intake sections planned based on the observations from the caregiver inputs and pre-intake records for the child which include medical history, dev history, family environment etc.
# Sections are created by the planner node. The assessor decides when a section is done.
class IntakeSection(BaseModel):
    id: str = Field(default_factory=new_id, description="Stable id.")
    what_to_learn: str = Field(description="What we want to understand in this section, in a sentence or two.")
    kind: Literal["concern", "background"] = Field(default="concern", description="concern = built around what the caregiver is worried about; background = a standard interview stage.")
    is_primary: bool = Field(default=False, description="True for the section about the caregiver's main concern. At most one.")
    order: int = Field(default=0, description="Place in the interview. Lower comes first. All concern sections share one place; the primary one goes first within it.")
    context_item_ids: list[str] = Field(default_factory=list, description="Concerns this section was built for. Used only so a concern is planned once.")
    already_known: str = Field(default="", description="What we already know that bears on this section, each item marked (form) or (caregiver). Updated by the Assessor each time it reviews the section, starting from the earlier text.")
    still_needed: str = Field(default="", description="What is still missing, from the Assessor. Empty when nothing is known yet or the section is done.")
    intake_status: IntakeSectionStatus = Field(default="Yet to start", description="Status of this section.")
    max_turns: int = Field(default=6, description="Maximum number of questions to spend on this section.")

class QuestionAnswer(BaseModel):
    question: str = Field(min_length=1, description="Question asked to the caregiver.")
    turn: int = Field(default=0, description="Turn number in which the question was asked.")

class Intake(BaseModel):
    id: str = Field(default_factory=new_id, description="Stable id (used by the merge reducer).")
    intake_section: IntakeSection = Field(description="Intake section this intake maps to.")
    q_n_as: list[QuestionAnswer] = Field(default_factory=list, description="Questions asked for this intake section. The number of entries is the turns used.")

# ---------- pre-intake record (the form the family fills in at onboarding) ----------
# Mirrors PROFILE_SCHEMA. Loaded once by the entry node and read-only afterwards.
# Every field has a default, so a partly filled record still loads.

Gender = Literal["male", "female", "non_binary", "other", "prefer_not_to_say"]
GradeYear = Literal[
    "pre_k", "kindergarten", "grade_1", "grade_2", "grade_3", "grade_4", "grade_5",
    "grade_6", "grade_7", "grade_8", "grade_9", "grade_10", "grade_11", "grade_12",
    "college_university", "not_in_school", "",
]
AgeStartedWalking = Literal[
    "before_9_months", "9_12_months", "12_15_months", "15_18_months", "18_24_months",
    "after_24_months", "not_yet_walking", "dont_remember", "",
]
AgeStartedTalking = Literal[
    "before_12_months", "12_18_months", "18_24_months", "24_30_months", "30_36_months",
    "after_36_months", "not_yet_talking", "dont_remember", "",
]
AgeToiletTrained = Literal[
    "before_2_years", "2_3_years", "3_4_years", "4_5_years", "after_5_years",
    "in_progress", "not_yet_started", "dont_remember", "",
]
SkillsAssessment = Literal[
    "advanced_for_age", "on_track_for_age", "some_challenges",
    "significant_challenges", "unsure_dont_know", "",
]
RelationshipToChild = Literal[
    "parent", "step_parent", "sibling", "step_sibling", "grandparent", "aunt_uncle",
    "cousin", "legal_guardian", "educator_teacher", "nanny_babysitter", "tutor",
    "therapist", "healthcare_provider", "other",
]
FamilyStructure = Literal[
    "nuclear_family", "single_parent_family", "extended_family",
    "blended_step_family", "foster_family", "adoptive_family",
    "grandparent_led_family", "other", "",
]
BirthOrder = Literal["only_child", "oldest_child", "middle_child", "youngest_child", "twin_multiple", ""]
VaccinationStatus = Literal[
    "up_to_date", "partially_vaccinated", "medical_or_religious_exemption", "dont_know_unsure", "",
]
DiagnosedConditionStatus = Literal["active_current", "controlled_with_treatment", "resolved", "in_remission"]
ProviderRole = Literal["primary_care", "specialty"]
ConcernChoice = Literal[
    "anxiety_or_worry", "sadness_or_depression", "behavioral_issues",
    "attention_or_focus_difficulties", "social_difficulties_or_isolation",
    "learning_challenges", "sleep_problems", "eating_difficulties",
    "response_to_trauma_or_stressful_events", "mood_swings",
    "self_harm_thoughts_or_behaviors", "routine_assessment", "other",
]


class ChildProfile(BaseModel):
    first_name: str = ""
    last_name: str = ""
    date_of_birth: str = Field(default="", description="ISO date, e.g. 2016-04-12.")
    gender: Optional[Gender] = None
    pronouns: str = ""
    school_name: str = ""
    grade_year: GradeYear = ""
    primary_language: str = ""
    other_languages: str = ""


class DevelopmentalHistory(BaseModel):
    age_started_walking: AgeStartedWalking = ""
    age_started_talking: AgeStartedTalking = ""
    age_toilet_trained: AgeToiletTrained = ""
    motor_skills_assessment: SkillsAssessment = ""
    communication_skills_assessment: SkillsAssessment = ""
    social_skills_assessment: SkillsAssessment = ""
    has_special_needs_diagnosis: Optional[bool] = None
    special_needs_details: str = ""
    other_developmental_concerns: str = ""


class FamilyBackground(BaseModel):
    family_structure: FamilyStructure = ""
    number_of_siblings: Optional[int] = None
    birth_order: BirthOrder = ""
    home_environment: str = ""
    cultural_religious_background: str = ""
    additional_family_information: str = ""


class SupportNetworkMember(BaseModel):
    relationship_to_child: RelationshipToChild
    first_name: str = ""
    last_name: str = ""
    age: Optional[int] = None
    lives_with_child: Optional[bool] = None


class MedicalHistory(BaseModel):
    has_diagnosed_medical_conditions: Optional[bool] = None
    current_medications: str = ""
    allergies: str = ""
    vaccination_status: VaccinationStatus = ""
    previous_hospitalizations_or_surgeries: str = ""
    family_medical_history: str = ""
    additional_medical_notes: str = ""


class DiagnosedCondition(BaseModel):
    condition_name: str = ""
    when_diagnosed: str = ""
    medications: str = ""
    status: DiagnosedConditionStatus = "active_current"


class Provider(BaseModel):
    name: str = ""
    practice_name: str = ""
    phone_number: str = ""
    email: str = ""
    specialty_label: str = ""


class ProviderLink(BaseModel):
    role: ProviderRole
    specialty_type: str = ""
    provider: Provider = Field(default_factory=Provider)


class ConcernsIntake(BaseModel):
    concerns: list[ConcernChoice] = Field(default_factory=list, description="Boxes the family ticked on the form.")
    additional_information: str = ""
    is_emergency_or_crisis: bool = False


class PreIntakeRecord(BaseModel):
    """What the family already filled in at onboarding. Not the caregiver's words in this conversation."""
    child: ChildProfile = Field(default_factory=ChildProfile)
    developmental_history: DevelopmentalHistory = Field(default_factory=DevelopmentalHistory)
    family_background: FamilyBackground = Field(default_factory=FamilyBackground)
    support_network_members: list[SupportNetworkMember] = Field(default_factory=list)
    medical_history: MedicalHistory = Field(default_factory=MedicalHistory)
    diagnosed_conditions: list[DiagnosedCondition] = Field(default_factory=list)
    provider_links: list[ProviderLink] = Field(default_factory=list)
    concerns_intake: ConcernsIntake = Field(default_factory=ConcernsIntake)

    def child_age_years(self, on: Optional[date] = None) -> Optional[float]:
        """Child's age in years from the date of birth, or None if it is missing or not a valid date."""
        try:
            dob = date.fromisoformat(self.child.date_of_birth)
        except ValueError:
            return None
        return round(((on or date.today()) - dob).days / 365.25, 2)


# Result of one guardrail check on the caregiver's latest message. Written by the Guardrails node.
class GuardrailResult(BaseModel):
    kind: GuardrailKind = Field(..., description="Which check produced this result.")
    level: GuardrailLevel = Field(default="none", description="none = nothing found, concern = flag and continue, urgent = stop.")
    reason: str = Field(default="", description="Why this was flagged, in plain words for the clinician.")
    quote: Optional[str] = Field(default=None, description="Exact caregiver words that triggered it.")
    turn: int = Field(default=0, description="Turn number in which it was raised.")

# State for the whole langgraph graph. Everything here is checkpointed.
# Fields marked "turn-local" have no reducer: the writing node overwrites them every turn.
class AgentState(BaseModel):
    # --- conversation ---
    messages: Annotated[list[AnyMessage], add_messages] = Field(default_factory=list)
    caregiver_input_summary: str = Field("", description="Summary of intake from the caregiver so far, calculated at the end of each turn.")
    status: IntakeStatus = Field(default="Yet to start", description="Status of intake for this caregiver/child.")

    child_id: Optional[str] = Field(default=None, description="Which child's pre-intake record to load.")

    # --- pre-intake record (loaded once by the entry node, read-only afterwards) ---
    record: Optional[PreIntakeRecord] = Field(
        default=None,
        description="What the family filled in at onboarding: child, development, family, medical, providers, concerns.",
    )

    # --- case file ---
    context_items: Annotated[list[ContextItem], merge_by_id] = Field(
        default_factory=list,
        description="The contextual info extracted from the caregiver inputs."
    )
    observations: Annotated[list[Observation], merge_by_id] = Field(
        default_factory=list,
        description="List of observations recorded based on the concerns raised so far."
    )
    intakes: Annotated[list[Intake], merge_by_id] = Field(
        default_factory=list,
        description="Intakes planned and executed for the caregiver based on the pre-intake record and first intake input.",
    )

    # --- what to ask about next (written by the Planner each turn; None when nothing is left) ---
    current_intake_id: Optional[str] = Field(default=None, description="Id of the intake section being worked on.")

    # --- safety ---
    guardrail_results: list[GuardrailResult] = Field(
        default_factory=list,
        description="Turn-local. Results of the guardrail checks on the latest message. Written by the Guardrails node.",
    )
    gate_outcome: GateOutcome = Field(
        default="clear",
        description="Turn-local. Gate decision for this turn: clear, flag (continue), or stop. Written by the Gate node.",
    )
    clinician_flags: Annotated[list[GuardrailResult], operator.add] = Field(
        default_factory=list,
        description="Durable. Every triggered result so far, appended by the Gate node, for the clinician handoff.",
    )


# What the caller may send into the graph.
class AgentInput(BaseModel):
    messages: Annotated[list[AnyMessage], add_messages] = Field(default_factory=list)
    child_id: Optional[str] = Field(default=None, description="Which child's pre-intake record to load. Only needed on the first turn.")

# What the caller gets back from the graph. Everything else in AgentState stays internal.
class AgentOutput(BaseModel):
    messages: Annotated[list[AnyMessage], add_messages] = Field(default_factory=list)
    status: IntakeStatus = Field(default="Yet to start")