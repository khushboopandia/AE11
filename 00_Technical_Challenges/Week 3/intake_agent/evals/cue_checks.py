"""Cue audit, the code side: parse a plain transcript, check every cue the model returns, count the results.

Nothing here calls a model, so all of it is unit-tested (tests/test_cue_audit.py). The model call, the retry and the
files live in cue_audit.py. Spec: evals/cue_audit/CUE_AUDIT_SCRIPT_SPEC.md.
"""
import json
import math
import re
from dataclasses import dataclass

CONCERN_AREAS = [
    "attention_executive", "learning_academic", "speech_language", "social_communication", "repetitive_restricted",
    "sensory_processing", "motor_coordination", "adaptive_daily_living", "memory_processing", "emotional_mood",
    "behavioral_regulation", "sleep", "skill_regression", "global_delay", "visuospatial_nonverbal",
]
BACKGROUND_AREAS = [
    "household_family_context", "referral_and_goals", "pregnancy_birth", "early_development_history",
    "medical_health", "family_history", "school_and_services", "prior_evaluations", "strengths_and_interests",
    "safety_or_adversity", "other",
]
AREAS = set(CONCERN_AREAS + BACKGROUND_AREAS)
SAFETY_AREA = "safety_or_adversity"  # counted on its own, kept out of the main rates until Khushboo decides
KINDS = {"concern", "background"}
LOW_N = 10  # a rate over fewer cues than this is marked low_n


class TranscriptError(ValueError):
    """The transcript does not have the expected layout. Raised instead of guessing."""


# --------------------------------------------------------------------------------------------------------------------
# Text normalization
# --------------------------------------------------------------------------------------------------------------------

_TRANSLATE = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-"})


def norm(text: str) -> str:
    """Spec normalization: straight quotes and apostrophes, en and em dashes to '-', whitespace runs collapsed,
    ends stripped. Case is kept. One addition: a literal backslash-n (the two characters, present in the opening
    caregiver message of every run because the input files carry it) counts as whitespace."""
    return " ".join(text.replace("\\n", " ").translate(_TRANSLATE).split())


# --------------------------------------------------------------------------------------------------------------------
# Transcript parsing
# --------------------------------------------------------------------------------------------------------------------

@dataclass
class Message:
    idx: int      # running position in reading order
    turn: int     # from the "### Turn N" heading
    speaker: str  # "Caregiver" or "Agent"
    text: str     # as written in the transcript


@dataclass
class Question:
    idx: int       # idx of the Agent message it belongs to
    turn: int
    sentence: str  # normalized sentence containing a "?"


_TURN_RE = re.compile(r"^### Turn (\d+)[ \t]*$", re.MULTILINE)
_CG, _AG = "**Caregiver:** ", "**Agent:** "
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])[\"')\]]*\s+")


@dataclass
class Transcript:
    messages: list[Message]

    def message(self, turn: int, speaker: str) -> Message | None:
        return next((m for m in self.messages if m.turn == turn and m.speaker == speaker), None)

    @property
    def turns(self) -> list[int]:
        return sorted({m.turn for m in self.messages})

    def questions(self) -> list[Question]:
        """Agent sentences that contain a question mark, one entry per sentence."""
        out = []
        for m in self.messages:
            if m.speaker == "Agent":
                for s in sentences(m.text):
                    if "?" in s:
                        out.append(Question(m.idx, m.turn, s))
        return out


def sentences(text: str) -> list[str]:
    return [s for s in _SENTENCE_SPLIT.split(norm(text)) if s]


def parse_transcript(text: str) -> Transcript:
    """Parse transcript_plain.md. Every turn must hold one '**Caregiver:** ' paragraph followed by one '**Agent:** '
    paragraph, turns must run 1, 2, 3 ... Anything else raises TranscriptError."""
    heads = list(_TURN_RE.finditer(text))
    if not heads:
        raise TranscriptError("no '### Turn N' headings found")
    messages: list[Message] = []
    for i, h in enumerate(heads):
        turn = int(h.group(1))
        if turn != i + 1:
            raise TranscriptError(f"turn headings out of sequence: expected Turn {i + 1}, found Turn {turn}")
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        block = text[h.end():end]
        if i + 1 == len(heads):  # the last block also holds the "---" / "End: ..." trailer
            block = re.split(r"\n---[ \t]*\n", block, maxsplit=1)[0]
        block = block.strip()
        if not block.startswith(_CG):
            raise TranscriptError(f"Turn {turn}: does not start with '{_CG.strip()}'")
        if block.count("\n" + _AG) != 1 or block.count(_CG) != 1:
            raise TranscriptError(f"Turn {turn}: expected exactly one Caregiver and one Agent message")
        caregiver, agent = block[len(_CG):].split("\n" + _AG)
        messages.append(Message(len(messages), turn, "Caregiver", caregiver.strip()))
        messages.append(Message(len(messages), turn, "Agent", agent.strip()))
    return Transcript(messages)


# --------------------------------------------------------------------------------------------------------------------
# Model output
# --------------------------------------------------------------------------------------------------------------------

def parse_output(raw: str) -> tuple[list | None, str | None]:
    """The model's reply as a list of cues, or (None, reason). A ```json fence around the object is tolerated."""
    s = raw.strip()
    fence = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", s, re.DOTALL)
    if fence:
        s = fence.group(1)
    try:
        obj = json.loads(s)
    except json.JSONDecodeError as e:
        return None, f"reply is not valid JSON ({e.msg} at line {e.lineno}, column {e.colno})"
    if not isinstance(obj, dict) or not isinstance(obj.get("cues"), list):
        return None, 'reply is not a JSON object with a "cues" list'
    return obj["cues"], None


# --------------------------------------------------------------------------------------------------------------------
# Checks
# --------------------------------------------------------------------------------------------------------------------

_FIELDS = {"cue_id": str, "turn": int, "quote": str, "area": str, "kind": str, "volunteered": bool,
           "borderline": bool, "reasoning": str, "addressed": bool}
_NULLABLE = {"addressing_turn": int, "addressing_quote": str}


def _is(value, typ) -> bool:
    return isinstance(value, typ) and not (typ is int and isinstance(value, bool))


def _schema_failures(cue) -> list[str]:
    if not isinstance(cue, dict):
        return ["cue is not a JSON object"]
    out = []
    for name, typ in _FIELDS.items():
        if name not in cue:
            out.append(f"missing field {name}")
        elif not _is(cue[name], typ):
            out.append(f"{name} should be {typ.__name__}")
    for name, typ in _NULLABLE.items():
        if name not in cue:
            out.append(f"missing field {name}")
        elif cue[name] is not None and not _is(cue[name], typ):
            out.append(f"{name} should be {typ.__name__} or null")
    if _is(cue.get("quote"), str) and not cue["quote"].strip():
        out.append("quote is empty")
    if _is(cue.get("area"), str) and cue["area"] not in AREAS:
        out.append(f"area '{cue['area']}' is not an allowed area name")
    if _is(cue.get("kind"), str) and cue["kind"] not in KINDS:
        out.append(f"kind '{cue['kind']}' is not concern or background")
    return out


def _where_else(t: Transcript, quote: str) -> str:
    hits = [f"{m.speaker} message of turn {m.turn}" for m in t.messages if quote in norm(m.text)]
    return f"; it appears in the {', '.join(hits)}" if hits else "; it appears nowhere in the transcript"


def _question_span_ok(agent_text: str, quote: str) -> bool:
    """True when some occurrence of the quote overlaps an Agent sentence that contains '?'."""
    text = norm(agent_text)
    spans, pos = [], 0
    for s in sentences(agent_text):
        start = text.index(s, pos)
        spans.append((start, start + len(s), "?" in s))
        pos = start + len(s)
    start = text.find(quote)
    while start != -1:
        end = start + len(quote)
        if any(q and a < end and start < b for a, b, q in spans):
            return True
        start = text.find(quote, start + 1)
    return False


def check_cues(t: Transcript, cues: list) -> list[dict]:
    """Every cue with a 'checks' dict (True, False, or None for not applicable), 'failures' (reasons), 'valid',
    and 'duplicate_flag'. The model's fields are kept unchanged at the top level."""
    ids = [c.get("cue_id") for c in cues if isinstance(c, dict)]
    quotes = [norm(c["quote"]) for c in cues if isinstance(c, dict) and _is(c.get("quote"), str)]
    out = []
    for cue in cues:
        failures = _schema_failures(cue)
        c = cue if isinstance(cue, dict) else {}
        if c.get("cue_id") is not None and ids.count(c.get("cue_id")) > 1:
            failures.append(f"cue_id {c['cue_id']} is used more than once")
        checks = {"schema_ok": not failures, "cue_quote_ok": False, "addressing_fields_ok": False,
                  "question_quote_ok": None, "order_ok": None}

        cg = None
        if _is(c.get("turn"), int) and _is(c.get("quote"), str) and c["quote"].strip():
            q = norm(c["quote"])
            cg = t.message(c["turn"], "Caregiver")
            if cg is None:
                failures.append(f"cue_quote_ok: there is no turn {c['turn']}")
            elif q not in norm(cg.text):
                failures.append(f"cue_quote_ok: quote is not in the Caregiver message of turn {c['turn']}"
                                + _where_else(t, q))
            else:
                checks["cue_quote_ok"] = True
        else:
            failures.append("cue_quote_ok: not checked, turn or quote missing or of the wrong type")

        addressed, a_turn, a_quote = c.get("addressed"), c.get("addressing_turn"), c.get("addressing_quote")
        if addressed is False:
            checks["addressing_fields_ok"] = a_turn is None and a_quote is None
            if not checks["addressing_fields_ok"]:
                failures.append("addressing_fields_ok: addressed is false but addressing_turn or addressing_quote is set")
        elif addressed is True:
            checks["addressing_fields_ok"] = _is(a_turn, int) and _is(a_quote, str) and bool(a_quote.strip())
            if not checks["addressing_fields_ok"]:
                failures.append("addressing_fields_ok: addressed is true but addressing_turn or addressing_quote is missing")
            checks["question_quote_ok"] = checks["order_ok"] = False
            if checks["addressing_fields_ok"]:
                aq = norm(a_quote)
                ag = t.message(a_turn, "Agent")
                if ag is None:
                    failures.append(f"question_quote_ok: there is no turn {a_turn}")
                elif aq not in norm(ag.text):
                    failures.append(f"question_quote_ok: addressing_quote is not in the Agent message of turn {a_turn}"
                                    + _where_else(t, aq))
                elif not _question_span_ok(ag.text, aq):
                    failures.append(f"question_quote_ok: addressing_quote in turn {a_turn} is not part of a question")
                else:
                    checks["question_quote_ok"] = True
                if ag is not None and cg is not None:
                    checks["order_ok"] = ag.idx > cg.idx
                    if not checks["order_ok"]:
                        failures.append(f"order_ok: the addressing question (turn {a_turn}) comes before the cue "
                                        f"(turn {c['turn']})")
                elif ag is not None:
                    failures.append("order_ok: not checked, the cue's own turn could not be found")
        else:
            failures.append("addressing_fields_ok: not checked, addressed is missing or not true/false")

        applicable = [v for v in checks.values() if v is not None]
        dup = _is(c.get("quote"), str) and quotes.count(norm(c["quote"])) > 1
        out.append({**c, "checks": checks, "valid": all(applicable), "failures": failures, "duplicate_flag": dup})
    return out


# --------------------------------------------------------------------------------------------------------------------
# Review aid: possible covers for not-addressed cues (never changes a label)
# --------------------------------------------------------------------------------------------------------------------

STOP_WORDS = set("""
a about above after again against all also am an and any are as at be because been before being below between both
but by can could did do does doing don down during each even ever few for from further get gets got had has have
having he her here hers herself him himself his how i if in into is it its itself just know like lot make me might
more most much my myself no nor not now of off on once only or other our ours ourselves out over own really said same
say says she should so some still such than that the their theirs them themselves then there these they thing things
this those through to too under until up us very was we were what when where which while who whom why will with
would yes you your yours yourself yourselves she's he's it's i'm i've i'd that's there's don't doesn't didn't can't
isn't wasn't won't they're we're you're let's kind sort one two maybe pretty quite usually sometimes always never
tell anything something everything mentioned sounds""".split())


def stem(word: str) -> str:
    for suffix in ("ingly", "edly", "ings", "ing", "ies", "ied", "ed", "es", "ly", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)] + ("y" if suffix in ("ies", "ied") else "")
    return word


def content_stems(text: str) -> set[str]:
    words = re.findall(r"[a-z][a-z']*", norm(text).lower())
    return {stem(w.strip("'")) for w in words if w.strip("'") not in STOP_WORDS and len(w.strip("'")) > 2}


def possible_covers(t: Transcript, cue: dict) -> list[dict]:
    """Later Agent questions that share a content word (by crude stem) with the cue quote."""
    cg = t.message(cue.get("turn"), "Caregiver") if _is(cue.get("turn"), int) else None
    if cg is None or not _is(cue.get("quote"), str):
        return []
    want = content_stems(cue["quote"])
    out = []
    for q in t.questions():
        if q.idx > cg.idx:
            shared = sorted(want & content_stems(q.sentence))
            if shared:
                out.append({"turn": q.turn, "question": q.sentence, "shared": shared})
    return out


# --------------------------------------------------------------------------------------------------------------------
# Summary
# --------------------------------------------------------------------------------------------------------------------

def _rate(cues: list[dict]) -> dict:
    n = len(cues)
    not_addr = sum(1 for c in cues if c["addressed"] is False)
    return {"n": n, "n_addressed": n - not_addr, "n_not_addressed": not_addr,
            "not_addressed_rate": round(not_addr / n, 3) if n else None, "low_n": n < LOW_N}


def _groups(cues: list[dict]) -> dict:
    by_kind = {k: _rate([c for c in cues if c["kind"] == k]) for k in sorted(KINDS)}
    areas = sorted({c["area"] for c in cues})
    return {"all": _rate(cues), "by_kind": by_kind, "by_area": {a: _rate([c for c in cues if c["area"] == a]) for a in areas}}


def summarize(checked: list[dict]) -> dict:
    valid = [c for c in checked if c["valid"]]
    main = [c for c in valid if c["area"] != SAFETY_AREA]
    n_all = len(checked)
    return {
        "n_cues_total": n_all,
        "n_cues_valid": len(valid),
        "n_cues_invalid": n_all - len(valid),
        "invalid_rate": round((n_all - len(valid)) / n_all, 3) if n_all else None,
        "n_duplicate_flagged": sum(1 for c in checked if c["duplicate_flag"]),
        "n_borderline": sum(1 for c in main if c["borderline"]),
        "main": {
            "note": f"valid cues, {SAFETY_AREA} excluded",
            "including_borderline": _groups(main),
            "excluding_borderline": _groups([c for c in main if not c["borderline"]]),
        },
        SAFETY_AREA: {"note": "kept out of the main rates until a decision is made", **_rate(
            [c for c in valid if c["area"] == SAFETY_AREA])},
    }


# --------------------------------------------------------------------------------------------------------------------
# Validation against human labels
# --------------------------------------------------------------------------------------------------------------------

def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", norm(text).lower())


def quotes_match(turn_a: int, quote_a: str, turn_b: int, quote_b: str) -> bool:
    """Same turn, and one quote contains the other or they share at least half the words of the longer quote."""
    if turn_a != turn_b:
        return False
    a, b = norm(quote_a).lower(), norm(quote_b).lower()
    if a in b or b in a:
        return True
    wa, wb = set(words(a)), set(words(b))
    return bool(wa and wb) and len(wa & wb) >= 0.5 * max(len(wa), len(wb))


def wilson(k: int, n: int, z: float = 1.96) -> list[float] | None:
    """95% Wilson score interval for k successes out of n."""
    if n == 0:
        return None
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [round(max(0.0, centre - half), 3), round(min(1.0, centre + half), 3)]
