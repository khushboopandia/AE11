"""Pre-intake record: load it, and turn it into text the Planner and Assessor can read. Plain code, no LLM."""
import re
from pathlib import Path

from .state import PreIntakeRecord

RECORDS_DIR = Path(__file__).resolve().parent.parent / "data" / "records"


def get_intake_record(child_id: str) -> PreIntakeRecord:
    """Load data/records/<child_id>.json. There is no no-record mode, so a missing file is an error."""
    path = RECORDS_DIR / f"{child_id}.json"
    if not path.exists():
        raise FileNotFoundError(f"No pre-intake record for child_id={child_id!r} (looked in {path}).")
    return PreIntakeRecord.model_validate_json(path.read_text(encoding="utf-8"))


def _label(value: str) -> str:
    """'12_15_months' -> '12-15 months', 'grade_2' -> 'grade 2'."""
    return re.sub(r"(?<=\d)_(?=\d)", "-", value).replace("_", " ")


def _yes_no(value, yes: str, no: str) -> str:
    """A yes/no form answer as text. An unanswered question (None) is skipped."""
    return "" if value is None else (yes if value else no)


def format_record(record: PreIntakeRecord) -> str:
    """The record as short lines of text. Empty fields are skipped."""
    c, d, f, m, ci = record.child, record.developmental_history, record.family_background, record.medical_history, record.concerns_intake
    pairs = [
        ("Age", f"{record.child_age_years()} years" if record.child_age_years() is not None else ""),
        ("School", ", ".join(x for x in [c.school_name, _label(c.grade_year)] if x)),
        ("Languages", ", ".join(x for x in [c.primary_language, c.other_languages] if x)),
        ("Age started walking", _label(d.age_started_walking)),
        ("Age started talking", _label(d.age_started_talking)),
        ("Age toilet trained", _label(d.age_toilet_trained)),
        ("Motor skills (family's view)", _label(d.motor_skills_assessment)),
        ("Communication skills (family's view)", _label(d.communication_skills_assessment)),
        ("Social skills (family's view)", _label(d.social_skills_assessment)),
        ("Special needs diagnosis", _yes_no(d.has_special_needs_diagnosis, "yes", "none") + (f": {d.special_needs_details}" if d.special_needs_details else "")),
        ("Other developmental concerns", d.other_developmental_concerns),
        ("Family structure", _label(f.family_structure)),
        ("Siblings", f"{f.number_of_siblings}" + (f", {_label(f.birth_order)}" if f.birth_order else "") if f.number_of_siblings is not None else ""),
        ("Home environment", f.home_environment),
        ("Cultural/religious background", f.cultural_religious_background),
        ("Other family information", f.additional_family_information),
        ("Support network", "; ".join(_label(p.relationship_to_child) + (f" {p.first_name}" if p.first_name else "") for p in record.support_network_members)),
        ("Diagnosed medical conditions", _yes_no(m.has_diagnosed_medical_conditions, "yes", "none")),
        ("Medications", m.current_medications),
        ("Allergies", m.allergies),
        ("Vaccinations", _label(m.vaccination_status)),
        ("Hospitalizations or surgeries", m.previous_hospitalizations_or_surgeries),
        ("Family medical history", m.family_medical_history),
        ("Other medical notes", m.additional_medical_notes),
        ("Recorded diagnoses", "; ".join(f"{x.condition_name} ({_label(x.status)})" for x in record.diagnosed_conditions if x.condition_name)),
        ("Providers", "; ".join(f"{p.provider.name or p.provider.practice_name} ({p.specialty_type or _label(p.role)})" for p in record.provider_links if p.provider.name or p.provider.practice_name)),
        ("Concerns ticked on the form", ", ".join(_label(x) for x in ci.concerns)),
        ("Family wrote on the form", ci.additional_information.strip()),
    ]
    lines = [f"- {k}: {v}" for k, v in pairs if v]
    return "\n".join(lines) if lines else "(the form is empty)"