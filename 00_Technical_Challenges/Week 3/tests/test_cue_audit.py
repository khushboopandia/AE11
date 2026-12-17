"""Unit tests for the cue audit checks (spec section 6). No model is called."""
import json

from intake_agent.evals import cue_audit as ca
from intake_agent.evals import cue_checks as cc

TRANSCRIPT = """# Conversation test-run

- child: test

### Turn 1

**Caregiver:** He's seven and he covers his ears at the vacuum.\\n\\nMy cousin had trouble with spelling.

**Agent:** Thanks for sharing that. What happens when he hears the vacuum?

### Turn 2

**Caregiver:** He runs to his room. It’s been like that since we moved.

**Agent:** That sounds hard. How is he sleeping?

### Turn 3

**Caregiver:** Fine, mostly.

**Agent:** You mentioned your cousin. What kind of spelling trouble did your cousin have?

---

End: Completed after 3 turns.
"""


def cue(**kw):
    base = {"cue_id": "c1", "turn": 1, "quote": "he covers his ears at the vacuum", "area": "sensory_processing",
            "kind": "concern", "volunteered": True, "borderline": False, "reasoning": "r", "addressed": True,
            "addressing_turn": 1, "addressing_quote": "What happens when he hears the vacuum?"}
    return {**base, **kw}


def checked(*cues):
    return cc.check_cues(cc.parse_transcript(TRANSCRIPT), list(cues))


def test_parse_transcript():
    t = cc.parse_transcript(TRANSCRIPT)
    assert [(m.idx, m.turn, m.speaker) for m in t.messages][:3] == [(0, 1, "Caregiver"), (1, 1, "Agent"), (2, 2, "Caregiver")]
    assert t.messages[-1].text.endswith("did your cousin have?")  # the End trailer is not part of the last message
    assert [q.turn for q in t.questions()] == [1, 2, 3]


def test_parse_fails_loudly():
    import pytest
    with pytest.raises(cc.TranscriptError):
        cc.parse_transcript(TRANSCRIPT.replace("### Turn 2", "### Turn 5"))
    with pytest.raises(cc.TranscriptError):
        cc.parse_transcript(TRANSCRIPT.replace("**Agent:** That sounds hard.", "Agent: That sounds hard."))


def test_valid_cue_passes():
    [c] = checked(cue())
    assert c["valid"], c["failures"]


def test_quote_not_in_transcript():
    [c] = checked(cue(quote="he screams at the blender"))
    assert c["checks"]["cue_quote_ok"] is False and not c["valid"]


def test_quote_from_wrong_turn():
    [c] = checked(cue(turn=2))
    assert c["checks"]["cue_quote_ok"] is False
    assert "Caregiver message of turn 1" in c["failures"][0]


def test_agent_words_as_cue():
    [c] = checked(cue(turn=1, quote="Thanks for sharing that."))
    assert c["checks"]["cue_quote_ok"] is False
    assert "Agent message of turn 1" in c["failures"][0]


def test_addressing_question_before_cue_earlier_turn():
    [c] = checked(cue(turn=2, quote="It's been like that since we moved.", addressing_turn=1))
    assert c["checks"]["order_ok"] is False and not c["valid"]


def test_addressing_question_same_turn_counts_but_not_earlier_in_same_turn():
    # Agent reply of the same turn comes after the caregiver message: allowed.
    [ok] = checked(cue())
    assert ok["checks"]["order_ok"] is True
    # A question in an earlier turn's agent message cannot address a cue raised in the next caregiver message.
    [bad] = checked(cue(turn=2, quote="He runs to his room.", addressing_turn=1))
    assert bad["checks"]["order_ok"] is False


def test_statement_is_not_a_question():
    [c] = checked(cue(turn=2, quote="He runs to his room.", addressing_turn=2, addressing_quote="That sounds hard."))
    assert c["checks"]["question_quote_ok"] is False and not c["valid"]
    [part] = checked(cue(turn=2, quote="He runs to his room.", addressing_turn=2, addressing_quote="How is he sleeping"))
    assert part["checks"]["question_quote_ok"] is True  # a piece of a question sentence counts


def test_curly_and_straight_apostrophes_match():
    [c] = checked(cue(turn=2, quote="It's been like that since we moved.", addressed=False,
                      addressing_turn=None, addressing_quote=None))
    assert c["valid"], c["failures"]


def test_literal_backslash_n_is_whitespace():
    [c] = checked(cue(quote="at the vacuum. My cousin", addressed=False, addressing_turn=None, addressing_quote=None))
    assert c["checks"]["cue_quote_ok"] is True


def test_not_addressed_with_quote_fails_fields():
    [c] = checked(cue(addressed=False, addressing_turn=None))
    assert c["checks"]["addressing_fields_ok"] is False and not c["valid"]


def test_schema_and_duplicates():
    a, b = checked(cue(area="hearing"), cue(cue_id="c1", kind="other"))
    assert a["checks"]["schema_ok"] is False and b["checks"]["schema_ok"] is False
    assert any("used more than once" in f for f in a["failures"])
    assert a["duplicate_flag"] and b["duplicate_flag"]
    [c] = checked(cue(turn=True))  # bool is not an int
    assert c["checks"]["schema_ok"] is False


def test_possible_covers():
    t = cc.parse_transcript(TRANSCRIPT)
    covers = cc.possible_covers(t, cue(quote="My cousin had trouble with spelling.", addressed=False))
    assert [c["turn"] for c in covers] == [3]


def _reply(*cues):
    return {"text": json.dumps({"cues": list(cues)}), "content": [], "meta": None}


def test_retry_runs_once_and_stops():
    t = cc.parse_transcript(TRANSCRIPT)
    calls = []

    def call(messages):
        calls.append(messages)
        return _reply(cue(quote="not in the transcript"))

    attempts = ca.audit(t, TRANSCRIPT, call)
    assert len(calls) == 2 and len(attempts) == 2
    assert calls[1][-1]["role"] == "user" and "c1" in calls[1][-1]["content"]
    assert ca.final_attempt(attempts) is attempts[1]
    assert not attempts[1]["all_valid"]


def test_no_retry_when_valid_and_retry_on_bad_json():
    t = cc.parse_transcript(TRANSCRIPT)
    calls = []
    ca.audit(t, TRANSCRIPT, lambda m: calls.append(m) or _reply(cue()))
    assert len(calls) == 1
    replies = iter([{"text": "not json", "content": [], "meta": None}, _reply(cue())])
    attempts = ca.audit(t, TRANSCRIPT, lambda m: next(replies))
    assert attempts[0]["parse_error"] and attempts[1]["all_valid"]


def test_summary_keeps_safety_and_invalid_out_of_main_rate():
    cues = checked(cue(), cue(cue_id="c2", quote="My cousin had trouble with spelling.", area="family_history",
                              kind="background", addressed=False, addressing_turn=None, addressing_quote=None),
                   cue(cue_id="c3", turn=2, quote="He runs to his room.", area="safety_or_adversity",
                       addressed=False, addressing_turn=None, addressing_quote=None),
                   cue(cue_id="c4", quote="nowhere"))
    s = cc.summarize(cues)
    assert (s["n_cues_valid"], s["n_cues_invalid"]) == (3, 1)
    main = s["main"]["including_borderline"]["all"]
    assert (main["n"], main["n_not_addressed"], main["low_n"]) == (2, 1, True)
    assert s["safety_or_adversity"]["n"] == 1


def test_quotes_match_and_wilson():
    assert cc.quotes_match(3, "covers his ears", 3, "he covers his ears at the vacuum")
    assert not cc.quotes_match(2, "covers his ears", 3, "he covers his ears at the vacuum")
    lo, hi = cc.wilson(8, 10)
    assert 0.4 < lo < 0.5 and 0.94 < hi < 0.96


def test_prompt_extraction():
    text = ca.prompt_text()
    assert text.startswith("You are auditing") and "PROMPT TEXT" not in text
    assert ca.prompt_version() == "cue_audit_" + ca.CURRENT_VERSION.replace("_", ".")
    ca.use_version("v0_1")
    try:
        assert ca.prompt_version() == "cue_audit_v0.1" and ca.prompt_text().startswith("You are auditing")
    finally:
        ca.use_version(ca.CURRENT_VERSION)


def test_carry_labels(tmp_path, monkeypatch):
    import csv
    monkeypatch.setattr(ca, "EVAL_DIR", tmp_path)
    monkeypatch.setattr(ca, "rel", str)  # tmp_path is outside the project folder
    run = "r1"
    old = tmp_path / "labels/v_old"
    old.mkdir(parents=True)
    with (old / f"{run}.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(ca.LABEL_COLUMNS)
        w.writerow([run, "c1", 1, "he covers his ears at the vacuum", "yes", "yes", 1, "What happens?", "asked"])
        w.writerow([run, "c2", 1, "My cousin had trouble with spelling.", "yes", "no", "", "", "never asked"])
        w.writerow([run, "c3", 3, "Fine, mostly.", "no", "", "", "", "plain answer"])
    with (old / f"{run}_extra_cues.csv").open("w", newline="") as f:
        csv.writer(f).writerows([ca.EXTRA_COLUMNS, [run, 2, "He runs to his room.", "missed"]])
    ca.use_version("v_new")
    try:
        (tmp_path / "runs/v_new" / run).mkdir(parents=True)
        new_cues = checked(cue(quote="covers his ears at the vacuum"),  # matches old c1 (contained)
                           cue(cue_id="c2", turn=2, quote="He runs to his room.", addressed=False,
                               addressing_turn=None, addressing_quote=None),  # matches the old extra cue
                           cue(cue_id="c3", turn=2, quote="It's been like that since we moved.", addressed=False,
                               addressing_turn=None, addressing_quote=None))  # new
        (tmp_path / "runs/v_new" / run / "audit_checked.json").write_text(json.dumps({"cues": new_cues}))
        ca.export_labels(run, force=False, carry_from="v_old")
        rows = ca._read_csv(tmp_path / "labels/v_new" / f"{run}.csv")
        assert [(r["is_cue"], r["addressed"], r["carried_from"]) for r in rows] == [
            ("yes", "yes", "v_old c1"), ("yes", "", "v_old extra cue"), ("", "", "new")]
        extras = ca._read_csv(tmp_path / "labels/v_new" / f"{run}_extra_cues.csv")
        assert [e["quote"] for e in extras] == ["My cousin had trouble with spelling."]  # old yes-cue the new list lacks
    finally:
        ca.use_version(ca.CURRENT_VERSION)
