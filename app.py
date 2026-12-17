"""Web interface for the electric circuits tutor.  Run:  python app.py"""
import os
import secrets
import time
from threading import Lock

from flask import Flask, abort, redirect, render_template, request, session, url_for

from engine import MASTERED, Tutor, explore
from knowledge import Knowledge, number

MAX_LEARNERS, MAX_AGE = 500, 2 * 60 * 60


def setting(name, default, problems):
    """Read one value for the 'try it yourself' circuit from the address."""
    text = request.args.get(name, "").strip()
    if not text:
        return default
    try:
        value = float(text[:12])
    except ValueError:
        value = 0
    if 0.1 <= value <= 1000:          # also rejects nan and inf
        return value
    problems.append("Use numbers from 0.1 to 1000.")
    return default


def create_app():
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get("TUTOR_SECRET_KEY") or secrets.token_hex(32),
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Strict",
        SESSION_COOKIE_SECURE=os.environ.get("TUTOR_HTTPS") == "1",
        MAX_CONTENT_LENGTH=4096)
    tutor = Tutor(Knowledge())
    learners, lock = {}, Lock()      # kept in memory only: nothing personal is stored
    app.tutor, app.learners = tutor, learners
    app.jinja_env.filters["number"] = number

    def current():
        now = time.time()
        with lock:
            for key in [k for k, (_, t) in learners.items() if now - t > MAX_AGE]:
                del learners[key]
            key = session.get("id")
            if key not in learners:
                if len(learners) >= MAX_LEARNERS:
                    del learners[min(learners, key=lambda k: learners[k][1])]
                key = session["id"] = secrets.token_urlsafe(16)
                learners[key] = (tutor.new_learner(), now)
            learner = learners[key][0]
            learners[key] = (learner, now)
        return learner

    @app.before_request
    def check_token():
        session.setdefault("token", secrets.token_urlsafe(16))
        if request.method == "POST" and not secrets.compare_digest(
                request.form.get("token", "").encode(), session["token"].encode()):
            abort(400, "This page has expired. Go back, refresh it and try again.")

    @app.after_request
    def headers(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; "
            "base-uri 'none'; frame-ancestors 'none'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.context_processor
    def shared():
        return dict(k=tutor.k, MASTERED=MASTERED, token=session.get("token", ""))

    @app.get("/")
    def home():
        return render_template("home.html")

    @app.get("/lessons")
    def lessons():
        return render_template("lessons.html", l=current(), tutor=tutor)

    @app.get("/lessons/<topic>")
    def lesson(topic):
        learner = current()
        if topic not in tutor.k.concepts:
            abort(404, "There is no lesson with that name.")
        concept, problems = tutor.k.concepts[topic], []
        values = {"V": setting("v", 12.0, problems), "R1": setting("r1", 6.0, problems)}
        if concept.lesson.circuit != "SingleResistorDiagram":
            values["R2"] = setting("r2", 3.0, problems)
        closed = request.args.get("switch") != "open"
        rows = explore(concept.lesson.circuit, values["V"], values["R1"], values.get("R2"), closed)
        return render_template("lesson.html", l=learner, c=concept, values=values, closed=closed, rows=rows,
                               problem=problems[0] if problems else "", due=tutor.lesson_due(learner) == topic)

    @app.post("/lessons/<topic>/done")
    def lesson_done(topic):
        learner = current()
        if topic not in tutor.k.concepts:
            abort(404, "There is no lesson with that name.")
        with lock:
            learner.read.add(topic)
        return redirect(url_for("learn"), 303)

    @app.get("/learn")
    def learn():
        learner = current()
        if not learner.question:
            return redirect(url_for("progress"))
        due = tutor.lesson_due(learner)
        if due:                        # teach first, then practise
            return redirect(url_for("lesson", topic=due))
        q = tutor.k.questions[learner.question]
        done = learner.result and (learner.result.correct or learner.attempts >= 2)
        return render_template("learn.html", l=learner, q=q, done=done, steps=tutor.explain(learner), tutor=tutor)

    @app.post("/answer")
    def answer():
        learner = current()
        if learner.question:
            with lock:
                tutor.answer(learner, request.form.get("answer", ""))
        return redirect(url_for("learn"), 303)

    @app.post("/next")
    def next_question():
        learner = current()
        with lock:
            if learner.result and (learner.result.correct or learner.attempts >= 2):
                tutor.next_question(learner)
        return redirect(url_for("learn"), 303)

    @app.get("/progress")
    def progress():
        return render_template("progress.html", l=current(), tutor=tutor)

    @app.post("/reset")
    def reset():
        with lock:
            learners.pop(session.get("id"), None)
        session.clear()
        return redirect(url_for("home"), 303)

    @app.errorhandler(400)
    @app.errorhandler(404)
    @app.errorhandler(413)
    def problem(error):
        return render_template("error.html", error=error), error.code

    return app


if __name__ == "__main__":
    from waitress import serve
    print("Loading the ontology and running the reasoner...")
    application = create_app()
    print("Ready. Open http://127.0.0.1:8000 in your browser. Press Ctrl+C to stop.")
    serve(application, host="127.0.0.1", port=8000)
