import psycopg
import pytest

from app import config, db_mongo, db_pg, rag, runner
from tests.cases import CASES


def play(number):
    _, _, visit, script = CASES[number - 1]
    runner.reset()
    cid = "C" + visit[1:]
    _, _, state, phone = runner.run([visit], {cid: script, "C11": {"keys": ["1"]}}, echo=False)
    said = " ".join(t["text"] for t in phone.transcript[cid] if t["speaker"] == "agent")
    booking = db_pg.query("SELECT * FROM schedule WHERE visit_id=%s AND status<>'cancelled'", visit)[0]
    return state, said, booking, cid


def human_reasons(state):
    return " | ".join(c["reason"] for c in state.get("human_cases", []))


def test_1_wrong_key():
    state, said, booking, cid = play(1)
    assert "not an option" in said and booking["status"] == "on_hold"
    assert len(db_pg.query("SELECT 1 FROM call_responses WHERE customer_id=%s AND outcome='wrong_key'", cid)) == 3


def test_2_no_answer():
    state, _, booking, cid = play(2)
    assert booking["status"] == "on_hold" and "No answer" in human_reasons(state)
    assert len(db_pg.query("SELECT 1 FROM call_responses WHERE customer_id=%s AND outcome='no_answer'", cid)) == 2


def test_3_not_home_after_confirm():
    state, said, booking, _ = play(3)
    assert booking["status"] == "on_hold" and "will not send the technician" in said


def test_4_vague_time():
    state, said, booking, _ = play(4)
    assert "Shall I book 2 to 4 pm" in said and booking["status"] == "on_hold"


def test_5_full_slot():
    state, said, booking, _ = play(5)
    assert "9 to 11 am is full" in said
    assert booking["slot"] == "S3" and booking["status"] == "confirmed"


def test_6_burning_smell():
    state, said, booking, _ = play(6)
    assert "switch off" in said
    assert state["human_cases"][0]["priority"] == "urgent"


def test_7_unknown_price():
    state, said, booking, _ = play(7)
    assert "I do not have that information" in said
    assert booking["status"] == "confirmed" and "not in the FAQ" in human_reasons(state)


def test_8_do_not_call():
    state, said, booking, cid = play(8)
    assert "will not call you again" in said
    assert db_pg.query("SELECT do_not_call FROM customers WHERE customer_id=%s", cid)[0]["do_not_call"]


def test_double_booking_blocked():
    runner.reset()
    with pytest.raises(psycopg.errors.UniqueViolation):
        db_pg.query("INSERT INTO schedule (visit_id,technician_id,visit_date,slot,status) "
                    "VALUES ('V04','T1',%s,'S1','booked')", config.tomorrow())


def test_failed_reschedule_keeps_old_booking():
    runner.reset()
    assert db_pg.move_booking("V09", config.tomorrow(), "S1", "full") is False
    rows = db_pg.query("SELECT slot FROM schedule WHERE visit_id='V09' AND status<>'cancelled'")
    assert [r["slot"] for r in rows] == ["S4"]


def test_rag_known_and_unknown():
    assert rag.answer("What is the visit charge?")[0]
    assert not rag.answer("How much will the repair cost?")[0]


def test_full_day_and_human_release():
    from langgraph.types import Command
    from app import telephony
    runner.reset()
    app, cfg, state, _ = runner.run([f"V{i:02d}" for i in range(1, 11)], telephony.mock_scripts(), echo=False)
    assert "__interrupt__" in state
    app.invoke(Command(resume={"V06": "release"}), cfg)
    rows = db_pg.tomorrows_schedule()
    keys = [(r["technician"], r["slot"]) for r in rows]
    assert len(keys) == len(set(keys))
    assert any("waiting list" in r["reason"] for r in rows)
    assert db_mongo.human_cases()


def test_garbled_answers_go_to_a_human():
    runner.reset()
    script = {"keys": ["1"], "replies": ["xx", "yy", "9 to 11"]}
    _, _, state, _ = runner.run(["V01"], {"C01": script}, echo=False)
    assert state["decisions"][0]["reason"] == "Problem or landmark is missing"


def test_unrecognised_time_is_checked_not_assumed():
    runner.reset()
    script = {"keys": ["1"], "replies": ["washer not draining", "near the bank", "hmm blah", "no"]}
    _, _, state, phone = runner.run(["V01"], {"C01": script}, echo=False)
    assert any("Shall I book 9 to 11 am" in t["text"] for t in phone.transcript["C01"])
    assert state["decisions"][0]["action"] == "on_hold"
