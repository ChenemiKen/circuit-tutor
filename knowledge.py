"""Load the ontology, run HermiT once, and keep what it inferred in memory.

One probe learner is created per misconception. The property chains depend only
on the misconceptions a learner shows, so the inferences for several
misconceptions are the union of the probes. This keeps answers instant and means
no real learner data is ever written to the ontology.
"""
import ast
import operator
import time
from dataclasses import dataclass, field
from pathlib import Path

from owlready2 import World, sync_reasoner_hermit

OWL_FILE = Path(__file__).with_name("circuits.owl")
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


def evaluate(rule, values):
    """Evaluate an arithmetic rule such as 'V / (R1 + R2)' without using eval()."""
    def walk(node):
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.BinOp) and type(node.op) in OPS:
            return OPS[type(node.op)](walk(node.left), walk(node.right))
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return float(node.value)
        if isinstance(node, ast.Name) and node.id in values:
            return values[node.id]
        raise ValueError(f"Rule not allowed: {rule}")
    return walk(ast.parse(rule, mode="eval"))


@dataclass
class Lesson:
    id: str
    goal: str
    prompt: str
    circuit: str
    steps: list            # (title, text) in teaching order
    example: str = ""
    working: list = field(default_factory=list)
    values: dict = field(default_factory=dict)
    answer: float = None


@dataclass
class Concept:
    id: str
    label: str
    formula: str
    explanation: str
    lesson: Lesson
    direct: list           # prerequisites typed into the ontology
    prerequisites: set = field(default_factory=set)   # including inferred ones


@dataclass
class Misconception:
    id: str
    label: str
    kind: str
    concept: str
    hint: str              # inferred: receivesHint
    lessons: set           # inferred: recommendedLesson, as concept ids
    review: set            # inferred: needsReview
    recommended: set       # inferred: recommendedQuestion
    foundations: set       # inferred: mayNeedFoundation


@dataclass
class Question:
    id: str
    text: str
    concept: str
    difficulty: int
    circuit: str
    values: dict
    unit: str = ""
    answer: float = None
    worked: str = ""
    errors: list = field(default_factory=list)    # (value, misconception, rule)
    options: list = field(default_factory=list)   # (id, text, correct, misconception)
    reveals: set = field(default_factory=set)     # inferred: canReveal


def number(x):
    return f"{x:.3g}" if abs(x) < 1000 else f"{x:.0f}"


class Knowledge:
    def __init__(self, path=OWL_FILE):
        world = World()
        onto = world.get_ontology("file://" + Path(path).resolve().as_posix()).load()
        names = lambda xs: {x.name for x in xs}
        label = lambda x: x.label.first() or x.name

        self.concepts = {c.name: Concept(c.name, label(c), c.formulaText, c.explanation,
                                         self._lesson(c.hasLesson), sorted(names(c.hasPrerequisite)))
                         for c in onto.Concept.instances()}
        probes = {}
        with onto:
            for m in onto.Misconception.instances():
                probes[m.name] = onto.Learner("probe_" + m.name, showsMisconception=[m])
            start = time.perf_counter()
            sync_reasoner_hermit(world, infer_property_values=True, debug=0)
            self.reasoning_seconds = time.perf_counter() - start

        for c in onto.Concept.instances():
            self.concepts[c.name].prerequisites = names(c.hasPrerequisite)
        self.misconceptions = {}
        for m in onto.Misconception.instances():
            p = probes[m.name]
            self.misconceptions[m.name] = Misconception(
                m.name, label(m), next(k.name for k in m.is_a if getattr(k, "name", "").endswith("Misconception")),
                m.aboutConcept.name, p.receivesHint[0].hintText,
                {c.name for c in onto.Concept.instances() if c.hasLesson in p.recommendedLesson},
                names(p.needsReview),
                names(p.recommendedQuestion), names(p.mayNeedFoundation))
        self.questions = {q.name: self._question(q) for q in onto.Question.instances()}
        self.inferred_classes = {n: sorted(names(onto[n].instances())) for n in
                                 ("FoundationConcept", "SeriesQuestion", "ParallelQuestion",
                                  "DiagnosticQuestion", "LearnerNeedingReview")}
        self.order = self._teaching_order()

    @staticmethod
    def _given(x):
        return {k: getattr(x, p) for k, p in
                [("V", "givenVoltage"), ("I", "givenCurrent"), ("R1", "givenR1"), ("R2", "givenR2")]
                if getattr(x, p, None) is not None}

    def _lesson(self, n):
        ordered = lambda xs: sorted(xs, key=lambda s: s.stepNumber)
        out = Lesson(n.name, n.learningGoal, n.tryPrompt, n.illustratedBy.name,
                     [(s.stepTitle, s.stepText) for s in ordered(n.hasStep)])
        e = n.hasWorkedExample
        if e:
            out.values = self._given(e)
            # The answer is calculated from the stored method, so it cannot be mistyped
            out.answer = evaluate(e.usesMethod.solutionRule, out.values)
            out.example = e.exampleText
            out.working = [s.stepText.format(answer=number(out.answer)) for s in ordered(e.hasExampleStep)]
        return out

    def _question(self, q):
        given = self._given(q)
        out = Question(q.name, q.questionText, q.testsConcept.name, q.difficulty,
                       q.hasCircuit.name, given, reveals={m.name for m in q.canReveal})
        if q.hasOption:
            out.options = [(o.name, o.optionText, bool(o.isCorrect), o.indicates.name if o.indicates else None)
                           for o in sorted(q.hasOption, key=lambda o: o.name)]
            return out
        t = q.hasType
        out.unit = t.asksFor.measuredIn.unitSymbol
        out.answer = evaluate(t.solutionRule, given)
        out.worked = t.workedSolution.format(answer=number(out.answer), **{k: number(v) for k, v in given.items()})
        out.errors = [(evaluate(e.errorRule, given), e.indicates.name, e.errorRule)
                      for e in sorted(t.hasErrorPattern, key=lambda e: e.name)]
        return out

    def _teaching_order(self):
        """Concepts sorted so that prerequisites always come first."""
        done = []
        while len(done) < len(self.concepts):
            ready = [c for c in self.concepts.values() if c.id not in done and set(c.direct) <= set(done)]
            if not ready:
                raise ValueError("The prerequisites form a loop")
            done.append(min(ready, key=lambda c: (len(c.prerequisites), c.id)).id)
        return done
