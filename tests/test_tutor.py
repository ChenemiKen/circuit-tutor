"""Tests are named after the requirements they check (see section 4a of the report)."""
import re

import pytest

from engine import MASTERED, InvalidAnswer, Tutor, close, explore, mark
from knowledge import evaluate, number


# FR1: the ontology holds the teaching knowledge and the reasoner extends it
def test_fr1_property_chain_infers_review_topic(k):
    assert k.misconceptions["InvertedDivision"].review == {"RearrangingOhmsLaw"}


def test_fr1_transitive_prerequisites_are_inferred(k):
    concept = k.concepts["ParallelCurrent"]
    assert "OhmsLaw" not in concept.direct and "OhmsLaw" in concept.prerequisites


def test_fr1_defined_classes_are_filled_by_reasoner(k):
    assert set(k.inferred_classes["FoundationConcept"]) == {
        "CircuitBasics", "OhmsLaw", "RearrangingOhmsLaw", "SeriesResistance", "ParallelResistance"}
    assert len(k.inferred_classes["LearnerNeedingReview"]) == len(k.misconceptions)
    assert len(k.inferred_classes["SeriesQuestion"]) == 9


def test_fr1_every_misconception_can_be_revealed(k):
    assert set().union(*(q.reveals for q in k.questions.values())) == set(k.misconceptions)


# FR2: every topic is taught before it is practised
def test_fr2_every_topic_has_a_full_lesson(k):
    for c in k.concepts.values():
        assert c.lesson.goal and c.lesson.prompt and len(c.lesson.steps) >= 3
        assert c.lesson.example or c.id == "CircuitBasics"


def test_fr2_course_starts_with_basics_and_respects_prerequisites(k):
    assert k.order[:2] == ["CircuitBasics", "OhmsLaw"]
    assert all(set(k.concepts[c].prerequisites) <= set(k.order[:i]) for i, c in enumerate(k.order))


def test_fr2_worked_examples_show_the_calculated_answer(k):
    for c in k.concepts.values():
        if c.lesson.example:
            assert number(c.lesson.answer) in c.lesson.working[-1]
            assert c.lesson.example not in {q.text for q in k.questions.values()}


def test_fr2_lesson_comes_before_the_first_question(app):
    client = app.test_client()
    page = client.get("/learn", follow_redirects=True)
    assert page.request.path == "/lessons/CircuitBasics" and "A circuit is a loop" in page.text
    page = client.post("/lessons/CircuitBasics/done", data={"token": token(page)}, follow_redirects=True)
    assert page.request.path == "/learn" and "Check answer" in page.text


# FR3: learners can experiment with a circuit
@pytest.mark.parametrize("circuit,values,expected", [
    ("SingleResistorDiagram", (12, 6, None), [2]), ("SingleResistorDiagram", (12, 6, None, False), [0]),
    ("SeriesDiagram", (12, 2, 4), [6, 2, 4, 8]), ("ParallelDiagram", (12, 6, 3), [2, 2, 4, 6])])
def test_fr3_explorer_follows_the_physics(circuit, values, expected):
    assert [v for _, v, _ in explore(circuit, *values)] == pytest.approx(expected)


def test_fr3_explorer_page_updates_and_rejects_bad_values(app):
    client = app.test_client()
    assert "1.5 A" in client.get("/lessons/OhmsLaw?v=9&r1=6").text
    for bad in ("0", "-5", "nan", "inf", "abc", "1e9"):
        page = client.get("/lessons/OhmsLaw", query_string={"r1": bad})
        assert page.status_code == 200 and "Use numbers from 0.1 to 1000" in page.text


# FR4: a struggling learner is sent back to the right lesson
def test_fr4_reasoner_recommends_the_lesson_behind_each_mistake(k):
    assert all(m.lessons == {m.concept} for m in k.misconceptions.values())


# FR5: answers are marked correctly
@pytest.mark.parametrize("qid,text", [
    ("FindCurrent_1", "3"), ("FindCurrent_1", "3 A"), ("FindCurrent_1", " 3.0amps "),
    ("FindParallelTotal_1", "3"), ("FindParallelTotal_4", "27.79"), ("FindResistance_3", "92 ohms")])
def test_fr5_right_answers(k, qid, text):
    assert mark(k.questions[qid], text).correct


# FR6: known mistakes are diagnosed, unknown ones are not guessed
@pytest.mark.parametrize("qid,text,expected", [
    ("FindCurrent_1", "48", "MultipliedInsteadOfDivided"), ("FindCurrent_1", "0.33", "InvertedDivision"),
    ("FindVoltage_1", "3", "DividedInsteadOfMultiplied"), ("FindParallelTotal_1", "12", "UsedSeriesRule"),
    ("FindParallelTotal_1", "0.33", "ForgotFinalReciprocal"), ("FindCurrent_1", "7.1", None),
    ("BasicsVoltage", "BasicsVoltage_2", "ConfusedVoltageAndCurrent"), ("ChoiceAddResistor", "ChoiceAddResistor_2", "BatteryGivesConstantCurrent")])
def test_fr6_diagnosis(k, qid, text, expected):
    result = mark(k.questions[qid], text)
    assert not result.correct and result.misconception == expected


def test_fr6_no_question_has_clashing_mistakes(k):
    clashes = []
    for q in k.questions.values():
        for value, m, _ in q.errors:
            if close(value, q.answer):
                clashes.append((q.id, m, "same as the right answer"))
            clashes += [(q.id, m, other) for v, other, _ in q.errors if other != m and close(value, v)]
    assert clashes == []


# FR7 and FR8: adaptive next question, and an explanation of the reasoning
def test_fr7_mistake_leads_to_a_question_that_can_recheck_it(k):
    tutor = Tutor(k)
    learner = tutor.new_learner()
    learner.mastery["CircuitBasics"] = 0.95
    tutor.next_question(learner)
    q = k.questions[learner.question]
    tutor.answer(learner, number(q.errors[0][0]))
    tutor.answer(learner, number(q.answer))
    tutor.next_question(learner)
    assert learner.question != q.id
    assert "DividedInsteadOfMultiplied" in k.questions[learner.question].reveals


def test_fr7_never_repeats_a_question_or_jumps_ahead_after_a_mistake(k):
    tutor = Tutor(k)
    for m in k.misconceptions:
        learner = tutor.new_learner()
        learner.mastery = {c: 0.95 for c in k.concepts}
        for _ in range(6):
            learner.active, before = {m: 1}, learner.question
            tutor.next_question(learner)
            assert learner.question != before
    learner = tutor.new_learner()
    learner.active = {"CurrentIsUsedUp": 1}
    for _ in range(6):
        tutor.next_question(learner)
        assert k.questions[learner.question].concept == "CircuitBasics"


def test_fr7_repeated_mistake_returns_to_weak_prerequisite(k):
    tutor = Tutor(k)
    learner = tutor.new_learner()
    learner.mastery["CircuitBasics"] = 0.95
    learner.active = {"InvertedDivision": 3}
    tutor.next_question(learner)
    assert k.questions[learner.question].concept == "OhmsLaw"


def test_fr7_perfect_learner_masters_everything_in_order(k):
    tutor, count = Tutor(k), 0
    learner = tutor.new_learner()
    while learner.question:
        q = k.questions[learner.question]
        assert tutor.unlocked(learner, q.concept)
        tutor.answer(learner, next(o[0] for o in q.options if o[2]) if q.options else str(round(q.answer, 4)))
        assert learner.result.correct
        tutor.next_question(learner)
        count += 1
        assert count < 40
    assert all(p >= MASTERED for p in learner.mastery.values())


def test_fr8_explanation_separates_stored_and_inferred(k):
    tutor = Tutor(k)
    learner = tutor.new_learner()
    learner.question = "FindVoltage_1"
    tutor.answer(learner, number(k.questions["FindVoltage_1"].errors[0][0]))
    kinds = [kind for kind, _ in tutor.explain(learner)]
    assert kinds[0] == "Checked by calculation" and "Worked out by the reasoner" in kinds


# NFR2: bad input is handled, and does not count as an attempt
@pytest.mark.parametrize("text", ["", "abc", "nan", "inf", "1e999", "3 V", "--3", "<script>", "9" * 50, None])
def test_nfr2_invalid_input(k, text):
    with pytest.raises(InvalidAnswer):
        mark(k.questions["FindCurrent_1"], text)
    tutor = Tutor(k)
    learner = tutor.new_learner()
    learner.question = "FindVoltage_1"
    tutor.answer(learner, "abc")
    assert learner.attempts == 0 and learner.error


@pytest.mark.parametrize("rule", ["__import__('os')", "V ** 9", "X + 1", "(1).real"])
def test_nfr2_ontology_rules_cannot_run_code(rule):
    with pytest.raises(ValueError):
        evaluate(rule, {"V": 1.0})


# FR9 and NFR3: the web interface, sessions and security
def token(page):
    return re.search(r'name="token" value="([^"]+)"', page.text)[1]


def at_question(app, client, qid):
    """Open a session, mark the lesson as read and put it at a chosen question."""
    client.get("/learn")
    with client.session_transaction() as s:
        learner = app.learners[s["id"]][0]
    learner.question = qid
    learner.read.add(app.tutor.k.questions[qid].concept)
    return client.get("/learn")


def test_fr9_wrong_then_right_through_the_browser_routes(app, k):
    client = app.test_client()
    page, q = at_question(app, client, "FindVoltage_1"), k.questions["FindVoltage_1"]
    data = {"token": token(page), "answer": number(q.errors[0][0])}
    page = client.post("/answer", data=data, follow_redirects=True)
    assert "divided instead of multiplying" in page.text and "Worked out by the reasoner" in page.text
    assert "/lessons/OhmsLaw" in page.text      # and it links back to the lesson
    assert q.worked not in page.text            # the answer is not given away on the first try
    page = client.post("/answer", data={**data, "answer": number(q.answer)}, follow_redirects=True)
    assert "Correct" in page.text
    assert "Divided instead of multiplying" in client.get("/progress").text


def test_nfr3_post_without_token_is_rejected(app):
    assert app.test_client().post("/answer", data={"answer": "3"}).status_code == 400


def test_nfr3_learners_are_separate_and_input_is_escaped(app):
    a, b = app.test_client(), app.test_client()
    page = at_question(app, a, "FindVoltage_1")
    page = a.post("/answer", data={"token": token(page), "answer": "<script>x"}, follow_redirects=True)
    assert "<script>x" not in page.text and "Enter a number" in page.text
    assert "Enter a number" not in at_question(app, b, "FindVoltage_1").text


def test_nfr3_security_headers_and_cookie(app):
    response = app.test_client().get("/learn")
    assert "default-src 'none'" in response.headers["Content-Security-Policy"]
    assert "HttpOnly" in response.headers["Set-Cookie"] and "SameSite=Strict" in response.headers["Set-Cookie"]


def test_fr9_every_page_loads(app):
    client = app.test_client()
    pages = ["/", "/lessons", "/progress"] + [f"/lessons/{c}" for c in app.tutor.k.concepts]
    assert all(client.get(p).status_code == 200 for p in pages)
    assert client.get("/nope").status_code == client.get("/lessons/nope").status_code == 404
