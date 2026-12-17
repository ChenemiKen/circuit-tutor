"""Tutoring logic: teach a topic, mark practice, diagnose mistakes, choose what is next."""
import math
import re
from dataclasses import dataclass, field

# Bayesian Knowledge Tracing settings (Corbett and Anderson, 1995).
# These are reasoned starting values, not fitted to learner data.
START, LEARN, SLIP, GUESS = 0.25, 0.15, 0.10, 0.10
MASTERED = 0.85
NUMBER = re.compile(r"^\s*(-?\d{1,7}(?:\.\d{1,6})?|-?\.\d{1,6})\s*(v|a|ω|Ω|ohms?|volts?|amps?|amperes?)?\s*$", re.I)
UNITS = {"v": "V", "volt": "V", "volts": "V", "a": "A", "amp": "A", "amps": "A", "ampere": "A",
         "amperes": "A", "ω": "Ω", "ohm": "Ω", "ohms": "Ω"}


class InvalidAnswer(ValueError):
    """The entry could not be marked. It does not count as an attempt."""


def close(given, target):
    """Allow 1%, or rounding to two decimal places, whichever is larger."""
    return abs(given - target) <= max(0.01 * abs(target), 0.0051)


def parse(text, unit):
    match = NUMBER.match(text or "")
    if not match:
        raise InvalidAnswer("Enter a number, such as 2.5. You can leave the unit out.")
    if match[2] and UNITS[match[2].lower()] != unit:
        raise InvalidAnswer(f"Check the unit. This question asks for an answer in {unit}.")
    return float(match[1])


@dataclass
class Result:
    correct: bool
    misconception: str = None
    rule: str = None


def mark(question, text):
    """Mark an answer. Returns a Result, or raises InvalidAnswer."""
    if question.options:
        for id_, _, right, misconception in question.options:
            if id_ == text:
                return Result(right, misconception)
        raise InvalidAnswer("Choose one of the options.")
    given = parse(text, question.unit)
    if close(given, question.answer):
        return Result(True)
    # Compare with every known mistake. Only name one if a single cause fits.
    matches = [(abs(given - v) / max(abs(v), 1e-9), m, r) for v, m, r in question.errors if close(given, v)]
    if len({m for _, m, _ in matches}) == 1:
        _, misconception, rule = min(matches)
        return Result(False, misconception, rule)
    return Result(False)


def update_mastery(p, correct, guess=GUESS):
    if correct:
        seen = p * (1 - SLIP) / (p * (1 - SLIP) + (1 - p) * guess)
    else:
        seen = p * SLIP / (p * SLIP + (1 - p) * (1 - guess))
    return seen + (1 - seen) * LEARN


@dataclass
class Learner:
    mastery: dict
    active: dict = field(default_factory=dict)     # misconception -> times shown since last cleared
    cleared: list = field(default_factory=list)
    seen: list = field(default_factory=list)       # question ids, oldest first
    history: list = field(default_factory=list)    # (question, correct first time, misconception)
    read: set = field(default_factory=set)         # topics whose lesson has been opened and finished
    question: str = None
    reason: str = ""
    attempts: int = 0
    result: Result = None
    answer: str = ""
    error: str = ""


def explore(circuit, voltage, r1, r2, switch_closed=True):
    """Values for the 'try it yourself' circuit, as (label, value, unit) rows."""
    if circuit == "SingleResistorDiagram":
        return [("Current", voltage / r1 if switch_closed else 0.0, "A")]
    if circuit == "SeriesDiagram":
        current = voltage / (r1 + r2)
        return [("Total resistance", r1 + r2, "Ω"), ("Current everywhere", current, "A"),
                ("Voltage across R1", current * r1, "V"), ("Voltage across R2", current * r2, "V")]
    return [("Total resistance", r1 * r2 / (r1 + r2), "Ω"), ("Current through R1", voltage / r1, "A"),
            ("Current through R2", voltage / r2, "A"), ("Total current", voltage / r1 + voltage / r2, "A")]


class Tutor:
    def __init__(self, knowledge):
        self.k = knowledge

    def new_learner(self):
        learner = Learner({c: START for c in self.k.concepts})
        self.next_question(learner)
        return learner

    def mastered(self, learner, concept):
        return learner.mastery[concept] >= MASTERED

    def unlocked(self, learner, concept):
        return all(self.mastered(learner, p) for p in self.k.concepts[concept].prerequisites)

    def lesson_due(self, learner):
        """The topic to teach before the current question, or None."""
        if not learner.question:
            return None
        concept = self.k.questions[learner.question].concept
        return None if concept in learner.read else concept

    def answer(self, learner, text):
        q = self.k.questions[learner.question]
        if learner.result and (learner.result.correct or learner.attempts >= 2):
            return
        learner.error, learner.answer = "", (text or "")[:40]
        try:
            result = mark(q, text)
        except InvalidAnswer as problem:
            learner.error = str(problem)
            return
        learner.attempts += 1
        learner.result = result
        if learner.attempts == 1:      # only the first try says what the learner already knew
            guess = 1 / len(q.options) if q.options else GUESS
            learner.mastery[q.concept] = update_mastery(learner.mastery[q.concept], result.correct, guess)
            learner.history.append((q.id, result.correct, result.misconception))
            if result.correct:
                # They could have made these mistakes here, and did not
                for m in q.reveals & set(learner.active):
                    del learner.active[m]
                    learner.cleared.append(m)
        if result.misconception:
            learner.active[result.misconception] = learner.active.get(result.misconception, 0) + 1

    def next_question(self, learner):
        learner.question, learner.reason = self._choose(learner)
        learner.attempts, learner.result, learner.answer, learner.error = 0, None, "", ""
        if learner.question:
            learner.seen.append(learner.question)

    def _pick(self, learner, ids, level):
        last = {q: i for i, q in enumerate(learner.seen)}
        # Least recently seen first, then closest difficulty
        return min(ids, key=lambda q: (last.get(q, -1), abs(self.k.questions[q].difficulty - level), q))

    def _level(self, p):
        return 1 if p < 0.5 else 2 if p < MASTERED else 3

    def _choose(self, learner):
        k = self.k
        if learner.active:
            name = max(learner.active, key=lambda m: (learner.active[m], m))
            m = k.misconceptions[name]
            # A mistake that keeps coming back sends the learner to a weak prerequisite
            weak = [c for c in m.foundations if not self.mastered(learner, c)]
            if learner.active[name] >= 3 and weak:
                concept = min(weak, key=lambda c: (learner.mastery[c], c))
                ids = [q.id for q in k.questions.values() if q.concept == concept]
                return (self._pick(learner, ids, 1),
                        f"This mistake has come up a few times: {m.label.lower()}. "
                        f"We are going back to {k.concepts[concept].label}, which it builds on.")
            reachable = [q.id for q in k.questions.values() if self.unlocked(learner, q.concept)]
            rechecks = [q for q in reachable if name in k.questions[q].reveals]
            last = learner.seen[-1:]
            # Best first: rechecks the mistake in its own topic, rechecks it elsewhere, practises the topic
            for ids in ([q for q in rechecks if q in m.recommended], rechecks,
                        [q for q in reachable if q in m.recommended]):
                ids = [q for q in ids if q not in last]
                if ids:
                    chosen = self._pick(learner, ids, 1)
                    then = ("This question checks whether that is sorted out." if name in k.questions[chosen].reveals
                            else "This question practises the topic behind it.")
                    return chosen, f"Your last mistake was: {m.label.lower()}. {then}"
        for concept in k.order:
            if not self.mastered(learner, concept) and self.unlocked(learner, concept):
                p = learner.mastery[concept]
                ids = [q.id for q in k.questions.values() if q.concept == concept]
                why = ("This is the next topic you are ready for" if p == START else "You are still building this topic")
                return self._pick(learner, ids, self._level(p)), f"{why}: {k.concepts[concept].label}."
        return None, "You have mastered every topic."

    def explain(self, learner):
        """The reasoning behind the feedback, as (kind, statement) steps."""
        r, q = learner.result, self.k.questions[learner.question]
        if not r or not r.misconception:
            return []
        m = self.k.misconceptions[r.misconception]
        concept = self.k.concepts[m.concept].label
        rule = (r.rule or "").replace("*", "×").replace("/", "÷")
        if "R2" not in q.values:
            rule = rule.replace("R1", "R")       # one resistor is simply labelled R in the diagram
        first = (f"Your answer matches the result of {rule} with these values." if r.rule else "The option you chose is linked to a known mistake.")
        steps = [("Checked by calculation" if r.rule else "Stored in the ontology", first),
                 ("Stored in the ontology", f"That pattern indicates: {m.label.lower()}."),
                 ("Stored in the ontology", f"That mistake is about: {concept}.")]
        steps += [("Worked out by the reasoner", f"You need to review: {self.k.concepts[c].label}.") for c in sorted(m.review)]
        steps += [("Worked out by the reasoner", f"The lesson to go back to is: {self.k.concepts[c].label}.") for c in sorted(m.lessons)]
        steps.append(("Worked out by the reasoner", f"{len(m.recommended)} questions would help you practise it."))
        if m.foundations:
            names = " or ".join(self.k.concepts[c].label for c in self.k.order if c in m.foundations)
            steps.append(("Worked out by the reasoner", f"If it keeps happening, go back to: {names}."))
        return steps
