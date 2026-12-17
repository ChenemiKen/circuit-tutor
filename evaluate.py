"""Reproduce the figures in section 4 of the report.  Run:  python evaluate.py

The learners here are SIMULATED. They test the tutor's logic, not whether real
people learn from it.
"""
import json
import random
import statistics as st
import time
from pathlib import Path

from app import create_app
from engine import mark
from knowledge import Knowledge


def diagnosis(k):
    """Enter every known wrong answer, rounded in several ways."""
    styles = {"3 significant figures": lambda x: f"{x:.3g}", "2 decimal places": lambda x: f"{x:.2f}",
              "1 decimal place": lambda x: f"{x:.1f}"}
    out = {}
    for style, fmt in styles.items():
        right = wrong = missed = accepted = total = 0
        for q in k.questions.values():
            for value, m, _ in q.errors:
                total += 1
                r = mark(q, f"{float(fmt(value)):.6f}")
                accepted += r.correct
                right += r.misconception == m
                wrong += r.misconception not in (None, m)
                missed += (not r.correct) and r.misconception is None
        out[style] = dict(total=total, correct=right, wrong_cause=wrong, no_cause=missed, marked_right=accepted)
    return out


def false_alarms(k, rng, n=200):
    """Random wrong answers between 0.1x and 10x the right one."""
    total = named = 0
    for q in k.questions.values():
        if q.options:
            continue
        for _ in range(n):
            r = mark(q, f"{q.answer * 10 ** rng.uniform(-1, 1):.4f}")
            if not r.correct:
                total += 1
                named += r.misconception is not None
    return dict(random_wrong_answers=total, given_a_cause=named)


def simulate(tutor, policy, misconception, rng, limit=40):
    """One learner who holds one misconception until they have had it
    diagnosed three times, and otherwise slips on 10% of questions."""
    k = tutor.k
    learner, held, told, gap, last = tutor.new_learner(), True, 0, [], None
    for n in range(1, limit + 1):
        if policy == "random":
            learner.question = rng.choice(list(k.questions))
            learner.attempts, learner.result = 0, None
        q = k.questions[learner.question]
        shown = [v for v, m, _ in q.errors if m == misconception] or \
                [o[0] for o in q.options if o[3] == misconception]
        if held and shown:
            if last:
                gap.append(n - last)
            last = n
            reply = shown[0] if q.options else f"{shown[0]:.4f}"
        elif rng.random() < 0.1:
            reply = next(o[0] for o in q.options if not o[2] and not o[3]) if q.options else f"{q.answer * 1.37:.4f}"
        else:
            reply = next(o[0] for o in q.options if o[2]) if q.options else f"{q.answer:.4f}"
        tutor.answer(learner, reply)
        if held and learner.result.misconception == misconception:
            told += 1
            if told == 3:
                return n, gap
        tutor.next_question(learner)
        if not learner.question:
            break
    return None, gap


def teaching(k):
    """Does every mistake have a complete route back to teaching?"""
    complete = [m.id for m in k.misconceptions.values()
                if m.lessons and m.hint and any(m.id in q.reveals for q in k.questions.values())]
    one = [m for m in k.misconceptions if sum(m in q.reveals for q in k.questions.values()) < 2]
    return dict(lessons=len(k.concepts), lesson_steps=sum(len(c.lesson.steps) for c in k.concepts.values()),
                worked_examples=sum(bool(c.lesson.example) for c in k.concepts.values()),
                mistakes_with_lesson_hint_and_question=len(complete), mistakes_with_only_one_question=one)


def speed(app):
    client = app.test_client()
    client.get("/learn")
    with client.session_transaction() as s:
        learner = app.learners[s["id"]][0]
    learner.read = set(app.tutor.k.concepts)
    learner.mastery.update(CircuitBasics=0.99)
    app.tutor.next_question(learner)
    times = []
    for _ in range(200):
        t = time.perf_counter()
        client.get("/learn")
        times.append((time.perf_counter() - t) * 1000)
    with client.session_transaction() as s:
        token = s["token"]
    lesson = []
    for _ in range(200):
        t = time.perf_counter()
        client.get("/lessons/ParallelResistance?v=9&r1=4&r2=8")
        lesson.append((time.perf_counter() - t) * 1000)
    posts = []
    for _ in range(200):
        client.post("/next", data={"token": token})
        t = time.perf_counter()
        client.post("/answer", data={"token": token, "answer": "3.1"})
        posts.append((time.perf_counter() - t) * 1000)
    q = lambda xs: dict(median_ms=round(st.median(xs), 2), p95_ms=round(sorted(xs)[int(.95 * len(xs))], 2))
    return dict(lesson=q(lesson), page=q(times), answer=q(posts))


def main():
    app, rng = create_app(), random.Random(7032)
    tutor, k = app.tutor, app.tutor.k
    res = dict(teaching=teaching(k), diagnosis=diagnosis(k), false_alarms=false_alarms(k, rng))
    res["simulated"] = {}
    for policy in ("adaptive", "random"):
        runs = [simulate(tutor, policy, m, rng) for m in sorted(k.misconceptions) for _ in range(200)]
        done = [n for n, _ in runs if n]
        gaps = [g for _, gs in runs for g in gs]
        res["simulated"][policy] = dict(learners=len(runs), finished=len(done),
            median_questions=st.median(done), mean_gap=round(st.mean(gaps), 2))
    res["speed"] = speed(app)
    res["reasoner_seconds"] = [round(Knowledge().reasoning_seconds, 2) for _ in range(5)]
    res["counts"] = dict(questions=len(k.questions), misconceptions=len(k.misconceptions), concepts=len(k.concepts),
                         error_patterns=sum(len(q.errors) for q in k.questions.values()))
    Path(__file__).with_name("evaluation.json").write_text(json.dumps(res, indent=2))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
