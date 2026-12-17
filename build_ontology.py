"""Write circuits.owl, the knowledge base for the circuits tutor.

Run once to create the file, then open it in Protege to inspect or extend it.
WARNING: running this again overwrites changes made in Protege.
"""
import sys
from pathlib import Path

from owlready2 import (
    AllDifferent, AllDisjoint, DataProperty, FunctionalProperty, Inverse,
    ObjectProperty, PropertyChain, Thing, TransitiveProperty, World, types)

from lessons import LESSONS

IRI = "http://www.semanticweb.org/circuits-tutor/circuits"
OUT = Path(__file__).with_name("circuits.owl")

# name: (label, formula, explanation, direct prerequisites)
CONCEPTS = {
    "CircuitBasics": ("Circuit basics", "A closed loop, a battery and a component",
        "Current flows only in a closed loop. The battery's voltage drives it and resistance opposes it.", []),
    "OhmsLaw": ("Ohm's law", "V = I × R",
        "The voltage across a resistor equals the current through it multiplied by its resistance.", ["CircuitBasics"]),
    "RearrangingOhmsLaw": ("Rearranging Ohm's law", "I = V ÷ R and R = V ÷ I",
        "To find current or resistance, divide the voltage by the quantity you already know.", ["OhmsLaw"]),
    "SeriesResistance": ("Series resistance", "R total = R1 + R2",
        "In series there is one path, so the current passes through every resistor and the resistances add.", ["OhmsLaw"]),
    "ParallelResistance": ("Parallel resistance", "1 ÷ R total = 1 ÷ R1 + 1 ÷ R2",
        "In parallel there is more than one path, so the total is smaller than the smallest resistor.", ["SeriesResistance"]),
    "SeriesCurrent": ("Current in a series circuit", "I = V ÷ (R1 + R2)",
        "Find the total resistance first. The same current flows at every point in the loop.",
        ["SeriesResistance", "RearrangingOhmsLaw"]),
    "ParallelCurrent": ("Total current in a parallel circuit", "I = V ÷ R total",
        "Find the total resistance first, then divide the supply voltage by it.",
        ["ParallelResistance", "RearrangingOhmsLaw"]),
}

# name: (subclass, label, concept, hint)
MISCONCEPTIONS = {
    "ConfusedVoltageAndCurrent": ("ConceptualMisconception", "Mixes up voltage and current", "CircuitBasics",
        "One of these flows through a component and the other is measured between two points. Which is which?"),
    "CurrentFlowsToGap": ("ConceptualMisconception", "Thinks current can flow as far as a gap", "CircuitBasics",
        "Charge would have to pile up at the gap. Can it keep flowing in one part of a single loop if it has stopped in another?"),
    "DividedInsteadOfMultiplied": ("FormulaMisconception", "Divided instead of multiplying", "OhmsLaw",
        "You divided the two values. If the current doubles through the same resistor, what should happen to the voltage?"),
    "MultipliedInsteadOfDivided": ("FormulaMisconception", "Multiplied instead of dividing", "RearrangingOhmsLaw",
        "You multiplied by the voltage. Start from V = I × R and get the quantity you want on its own. What do you have to do to both sides?"),
    "InvertedDivision": ("FormulaMisconception", "Divided the wrong way round", "RearrangingOhmsLaw",
        "You chose division, but check the order. Should a bigger voltage make this answer bigger or smaller?"),
    "UsedParallelRule": ("CircuitMisconception", "Used the parallel rule on a series circuit", "SeriesResistance",
        "Trace the loop with your finger. Is there ever a point where the current can choose between two paths?"),
    "UsedSeriesRule": ("CircuitMisconception", "Used the series rule on a parallel circuit", "ParallelResistance",
        "You added the resistors. Adding a second path gives the current another way round. Should that raise or lower the total resistance?"),
    "ForgotFinalReciprocal": ("CircuitMisconception", "Stopped before the final reciprocal", "ParallelResistance",
        "Your working is nearly there. The sum you found is 1 ÷ R total. What is left to do?"),
    "AveragedResistors": ("CircuitMisconception", "Averaged the resistors", "SeriesResistance",
        "You found the average of the two resistors. Think about what the current meets on its way round this circuit."),
    "IgnoredAResistor": ("CircuitMisconception", "Left out one resistor", "SeriesResistance",
        "Your answer uses only one of the resistors. Which resistors affect the current leaving the battery?"),
    "BatteryGivesConstantCurrent": ("ConceptualMisconception", "Thinks a battery always supplies the same current", "CircuitBasics",
        "A battery keeps the voltage steady. If the voltage stays the same and the resistance goes up, is it easier or harder for current to flow?"),
    "CurrentIsUsedUp": ("ConceptualMisconception", "Thinks current is used up by components", "CircuitBasics",
        "Charge is not used up. If less current left a resistor than entered it, where would the extra charge go?"),
    "MoreResistorsMoreResistance": ("ConceptualMisconception", "Thinks extra resistors always raise the total", "ParallelResistance",
        "Think of opening a second checkout in a busy shop. Does another path make it harder or easier to get through?"),
}

S, P = "(R1 + R2)", "(R1 * R2 / (R1 + R2))"
# name: (concept, quantity, circuit, solution rule, worked solution, {misconception: error rules})
TYPES = {
    "FindVoltage": ("OhmsLaw", "Voltage", "SingleResistorCircuit", "I * R1",
        "V = I × R = {I} × {R1} = {answer} V",
        {"DividedInsteadOfMultiplied": ["I / R1", "R1 / I"]}),
    "FindCurrent": ("RearrangingOhmsLaw", "Current", "SingleResistorCircuit", "V / R1",
        "I = V ÷ R = {V} ÷ {R1} = {answer} A",
        {"MultipliedInsteadOfDivided": ["V * R1"], "InvertedDivision": ["R1 / V"]}),
    "FindResistance": ("RearrangingOhmsLaw", "Resistance", "SingleResistorCircuit", "V / I",
        "R = V ÷ I = {V} ÷ {I} = {answer} Ω",
        {"MultipliedInsteadOfDivided": ["V * I"], "InvertedDivision": ["I / V"]}),
    "FindSeriesTotal": ("SeriesResistance", "Resistance", "SeriesCircuit", S,
        "R total = R1 + R2 = {R1} + {R2} = {answer} Ω",
        {"UsedParallelRule": [P], "AveragedResistors": [S + " / 2"]}),
    "FindParallelTotal": ("ParallelResistance", "Resistance", "ParallelCircuit", P,
        "1 ÷ R total = 1 ÷ {R1} + 1 ÷ {R2}, so R total = {answer} Ω",
        {"UsedSeriesRule": [S], "ForgotFinalReciprocal": ["1 / R1 + 1 / R2"]}),
    "FindSeriesCurrent": ("SeriesCurrent", "Current", "SeriesCircuit", "V / " + S,
        "R total = {R1} + {R2}, so I = {V} ÷ ({R1} + {R2}) = {answer} A",
        {"UsedParallelRule": ["V / " + P], "IgnoredAResistor": ["V / R1", "V / R2"],
         "MultipliedInsteadOfDivided": ["V * " + S], "InvertedDivision": [S + " / V"]}),
    "FindParallelCurrent": ("ParallelCurrent", "Current", "ParallelCircuit", "V / " + P,
        "I = V ÷ R1 + V ÷ R2 = {V} ÷ {R1} + {V} ÷ {R2} = {answer} A",
        {"UsedSeriesRule": ["V / " + S], "IgnoredAResistor": ["V / R1", "V / R2"],
         "MultipliedInsteadOfDivided": ["V * " + P], "InvertedDivision": [P + " / V"]}),
}

# type: [(difficulty, given values)]
NUMERIC = {
    "FindVoltage": [(1, dict(I=2, R1=6)), (1, dict(I=3, R1=5)), (2, dict(I=0.5, R1=12)), (3, dict(I=0.25, R1=48))],
    "FindCurrent": [(1, dict(V=12, R1=4)), (2, dict(V=9, R1=18)), (3, dict(V=230, R1=46))],
    "FindResistance": [(1, dict(V=12, I=2)), (2, dict(V=6, I=0.5)), (3, dict(V=230, I=2.5))],
    "FindSeriesTotal": [(1, dict(R1=4, R2=8)), (1, dict(R1=10, R2=15)), (2, dict(R1=2.5, R2=7.5)), (3, dict(R1=47, R2=68))],
    "FindParallelTotal": [(1, dict(R1=6, R2=6)), (1, dict(R1=3, R2=6)), (2, dict(R1=20, R2=30)), (3, dict(R1=47, R2=68))],
    "FindSeriesCurrent": [(1, dict(V=12, R1=2, R2=4)), (2, dict(V=9, R1=10, R2=20)), (3, dict(V=24, R1=15, R2=33))],
    "FindParallelCurrent": [(1, dict(V=12, R1=6, R2=3)), (2, dict(V=6, R1=20, R2=30)), (3, dict(V=24, R1=15, R2=33))],
}

# name: (concept, circuit, difficulty, text, [(option, correct, misconception)])
CHOICE = {
    "BasicsVoltage": ("CircuitBasics", "SingleResistorDiagram", 1, "Which of these describes voltage?",
        [("The energy transferred by each unit of charge between two points", True, None),
         ("The amount of charge passing a point each second", False, "ConfusedVoltageAndCurrent"),
         ("How strongly a component opposes current", False, None)]),
    "BasicsOpenSwitch": ("CircuitBasics", "OpenSwitchDiagram", 1,
        "The switch in this circuit is open. Where does current flow?",
        [("Nowhere in the circuit", True, None),
         ("From the battery as far as the switch", False, "CurrentFlowsToGap"),
         ("All the way round the circuit", False, None)]),
    "BasicsMoreResistance": ("CircuitBasics", "SingleResistorDiagram", 2,
        "The resistor is swapped for one with a larger resistance. The battery stays the same. What happens to the current?",
        [("It decreases", True, None), ("It stays the same", False, "BatteryGivesConstantCurrent"), ("It increases", False, None)]),
    "BasicsReturn": ("CircuitBasics", "SingleResistorDiagram", 2,
        "How does the current returning to the battery compare with the current leaving it?",
        [("It is the same", True, None), ("It is smaller", False, "CurrentIsUsedUp"), ("It is larger", False, None)]),
    "BasicsBatteryAlone": ("CircuitBasics", "BatteryAloneDiagram", 3,
        "Nothing is connected to this battery. What is true?",
        [("There is a voltage across it but no current", True, None),
         ("There is no voltage because there is no current", False, "ConfusedVoltageAndCurrent"),
         ("There is a current but no voltage", False, None)]),
    "ChoiceAddResistor": ("SeriesCurrent", "SeriesDiagram", 2,
        "A second resistor is added in series with the first. The battery stays the same. What happens to the current from the battery?",
        [("It decreases", True, None), ("It stays the same", False, "BatteryGivesConstantCurrent"), ("It increases", False, None)]),
    "ChoiceCurrentAlongLoop": ("SeriesCurrent", "SeriesDiagram", 1,
        "How does the current after the second resistor compare with the current before the first?",
        [("It is the same", True, None), ("It is smaller", False, "CurrentIsUsedUp"), ("It is larger", False, None)]),
    "ChoiceAddBranch": ("ParallelResistance", "ParallelDiagram", 1,
        "A second resistor is added in parallel with the first. What happens to the total resistance?",
        [("It decreases", True, None), ("It increases", False, "MoreResistorsMoreResistance"), ("It stays the same", False, None)]),
}

QUANTITIES = {"Voltage": ("Volt", "V"), "Current": ("Ampere", "A"), "Resistance": ("Ohm", "Ω")}
TEXT = {
    "FindVoltage": "A current of {I} A flows through a {R1} Ω resistor. What is the voltage across it?",
    "FindCurrent": "A {R1} Ω resistor is connected to a {V} V battery. What current flows through it?",
    "FindResistance": "A current of {I} A flows through a resistor with {V} V across it. What is its resistance?",
    "FindSeriesTotal": "A {R1} Ω and a {R2} Ω resistor are connected in series. What is the total resistance?",
    "FindParallelTotal": "A {R1} Ω and a {R2} Ω resistor are connected in parallel. What is the total resistance?",
    "FindSeriesCurrent": "A {R1} Ω and a {R2} Ω resistor are in series with a {V} V battery. What current leaves the battery?",
    "FindParallelCurrent": "A {R1} Ω and a {R2} Ω resistor are in parallel across a {V} V battery. What total current leaves the battery?",
}


def add_lessons(ind, add, names):
    for n, (goal, prompt, steps, example) in LESSONS.items():
        diagram = ("ParallelDiagram" if n.startswith("Parallel") else
                   "SeriesDiagram" if n.startswith("Series") else "SingleResistorDiagram")
        lesson = add("Lesson", "Lesson_" + n, learningGoal=goal, tryPrompt=prompt, illustratedBy=ind[diagram],
                     hasStep=[add("LessonStep", f"Lesson_{n}_{i}", stepNumber=i, stepTitle=title, stepText=text)
                              for i, (title, text) in enumerate(steps, 1)])
        if example:
            method, given, text, working = example
            lesson.hasWorkedExample = add(
                "WorkedExample", "Example_" + n, exampleText=text, usesMethod=ind[method],
                hasExampleStep=[add("ExampleStep", f"Example_{n}_{i}", stepNumber=i, stepText=line)
                                for i, line in enumerate(working, 1)],
                **{names[k]: float(v) for k, v in given.items()})
        ind[n].hasLesson = lesson


def build(path=OUT):
    onto = World().get_ontology(IRI + "#")
    with onto:
        def cls(name, *parents):
            return types.new_class(name, parents or (Thing,))

        def obj(name, domain, range_, *kinds):
            p = types.new_class(name, (ObjectProperty, *kinds))
            p.domain, p.range = [domain], [range_]
            return p

        def data(name, domain, kind):
            p = types.new_class(name, (DataProperty, FunctionalProperty))
            p.domain, p.range = [domain], [kind]
            return p

        Concept, Misconception, Question, Hint, Learner, Circuit = map(
            cls, ["Concept", "Misconception", "Question", "Hint", "Learner", "Circuit"])
        QuestionType, ErrorPattern, AnswerOption, Quantity, Unit = map(
            cls, ["QuestionType", "ErrorPattern", "AnswerOption", "Quantity", "Unit"])
        Lesson, LessonStep, WorkedExample, ExampleStep = map(
            cls, ["Lesson", "LessonStep", "WorkedExample", "ExampleStep"])
        AllDisjoint([Concept, Misconception, Question, Hint, Learner, Circuit,
                     Lesson, LessonStep, WorkedExample, ExampleStep, QuestionType, ErrorPattern, AnswerOption, Quantity, Unit])
        kinds = [cls(n, Misconception) for n in
                 ("FormulaMisconception", "CircuitMisconception", "ConceptualMisconception")]
        AllDisjoint(kinds)
        circuits = [cls(n, Circuit) for n in ("SingleResistorCircuit", "SeriesCircuit", "ParallelCircuit", "OpenCircuit")]
        AllDisjoint(circuits)
        NumericQuestion, ChoiceQuestion = cls("NumericQuestion", Question), cls("ChoiceQuestion", Question)
        AllDisjoint([NumericQuestion, ChoiceQuestion])

        hasPrerequisite = obj("hasPrerequisite", Concept, Concept, TransitiveProperty)
        isPrerequisiteOf = obj("isPrerequisiteOf", Concept, Concept)
        isPrerequisiteOf.inverse_property = hasPrerequisite
        testsConcept = obj("testsConcept", Question, Concept, FunctionalProperty)
        testedBy = obj("testedBy", Concept, Question)
        testedBy.inverse_property = testsConcept
        aboutConcept = obj("aboutConcept", Misconception, Concept, FunctionalProperty)
        hasHint = obj("hasHint", Misconception, Hint, FunctionalProperty)
        hasCircuit = obj("hasCircuit", Question, Circuit, FunctionalProperty)
        hasType = obj("hasType", NumericQuestion, QuestionType, FunctionalProperty)
        hasErrorPattern = obj("hasErrorPattern", QuestionType, ErrorPattern)
        hasOption = obj("hasOption", ChoiceQuestion, AnswerOption)
        indicates = obj("indicates", ErrorPattern | AnswerOption, Misconception, FunctionalProperty)
        asksFor = obj("asksFor", QuestionType, Quantity, FunctionalProperty)
        measuredIn = obj("measuredIn", Quantity, Unit, FunctionalProperty)
        showsMisconception = obj("showsMisconception", Learner, Misconception)

        hasLesson = obj("hasLesson", Concept, Lesson, FunctionalProperty)
        hasStep = obj("hasStep", Lesson, LessonStep)
        hasWorkedExample = obj("hasWorkedExample", Lesson, WorkedExample, FunctionalProperty)
        hasExampleStep = obj("hasExampleStep", WorkedExample, ExampleStep)
        usesMethod = obj("usesMethod", WorkedExample, QuestionType, FunctionalProperty)
        illustratedBy = obj("illustratedBy", Lesson, Circuit, FunctionalProperty)

        # Inferred by the reasoner, never typed in
        needsReview = obj("needsReview", Learner, Concept)
        needsReview.property_chain.append(PropertyChain([showsMisconception, aboutConcept]))
        receivesHint = obj("receivesHint", Learner, Hint)
        receivesHint.property_chain.append(PropertyChain([showsMisconception, hasHint]))
        recommendedLesson = obj("recommendedLesson", Learner, Lesson)
        recommendedLesson.property_chain.append(PropertyChain([needsReview, hasLesson]))
        recommendedQuestion = obj("recommendedQuestion", Learner, Question)
        recommendedQuestion.property_chain.append(PropertyChain([needsReview, testedBy]))
        mayNeedFoundation = obj("mayNeedFoundation", Learner, Concept)
        mayNeedFoundation.property_chain.append(PropertyChain([needsReview, hasPrerequisite]))
        canReveal = obj("canReveal", Question, Misconception)
        canReveal.property_chain.append(PropertyChain([hasType, hasErrorPattern, indicates]))
        canReveal.property_chain.append(PropertyChain([hasOption, indicates]))

        for name, domain, kind in [
                ("formulaText", Concept, str), ("explanation", Concept, str), ("hintText", Hint, str),
                ("questionText", Question, str), ("difficulty", Question, int),
                ("learningGoal", Lesson, str), ("tryPrompt", Lesson, str), ("stepTitle", LessonStep, str),
                ("stepText", LessonStep | ExampleStep, str), ("stepNumber", LessonStep | ExampleStep, int),
                ("exampleText", WorkedExample, str),
                ("givenVoltage", NumericQuestion | WorkedExample, float),
                ("givenCurrent", NumericQuestion | WorkedExample, float),
                ("givenR1", NumericQuestion | WorkedExample, float),
                ("givenR2", NumericQuestion | WorkedExample, float),
                ("solutionRule", QuestionType, str), ("workedSolution", QuestionType, str),
                ("errorRule", ErrorPattern, str), ("optionText", AnswerOption, str),
                ("isCorrect", AnswerOption, bool), ("unitSymbol", Unit, str)]:
            data(name, domain, kind)

        # Constraints
        Concept.is_a.append(hasLesson.exactly(1, Lesson))
        Lesson.is_a.append(hasStep.min(1, LessonStep))
        WorkedExample.is_a += [usesMethod.exactly(1, QuestionType), hasExampleStep.min(1, ExampleStep)]
        Misconception.is_a += [aboutConcept.exactly(1, Concept), hasHint.exactly(1, Hint)]
        Question.is_a += [testsConcept.exactly(1, Concept), hasCircuit.exactly(1, Circuit)]
        NumericQuestion.is_a.append(hasType.exactly(1, QuestionType))
        ChoiceQuestion.is_a.append(hasOption.min(2, AnswerOption))
        ErrorPattern.is_a.append(indicates.exactly(1, Misconception))
        QuestionType.is_a.append(hasErrorPattern.some(ErrorPattern))

        # Defined classes: membership is worked out by the reasoner
        cls("FoundationConcept", Concept).equivalent_to.append(Concept & isPrerequisiteOf.some(Concept))
        cls("SeriesQuestion", Question).equivalent_to.append(Question & hasCircuit.some(circuits[1]))
        cls("ParallelQuestion", Question).equivalent_to.append(Question & hasCircuit.some(circuits[2]))
        cls("DiagnosticQuestion", Question).equivalent_to.append(Question & canReveal.some(Misconception))
        cls("LearnerNeedingReview", Learner).equivalent_to.append(Learner & needsReview.some(Concept))

        ind = {}

        def add(kind, name, label=None, **values):
            ind[name] = onto[kind](name, **values)
            if label:
                ind[name].label = [label]
            return ind[name]

        for q, (unit, symbol) in QUANTITIES.items():
            add("Unit", unit, unitSymbol=symbol)
            add("Quantity", q, measuredIn=ind[unit])
        for c in circuits[:3]:
            add(c.name, c.name.replace("Circuit", "Diagram"))
        add("OpenCircuit", "OpenSwitchDiagram")
        add("OpenCircuit", "BatteryAloneDiagram")
        names = {"V": "givenVoltage", "I": "givenCurrent", "R1": "givenR1", "R2": "givenR2"}
        for n, (label, formula, text, _) in CONCEPTS.items():
            add("Concept", n, label, formulaText=formula, explanation=text)
        for n, (*_, pre) in CONCEPTS.items():
            ind[n].hasPrerequisite = [ind[p] for p in pre]
        for n, (kind, label, concept, hint) in MISCONCEPTIONS.items():
            add("Hint", "Hint_" + n, hintText=hint)
            add(kind, n, label, aboutConcept=ind[concept], hasHint=ind["Hint_" + n])
        for n, (concept, quantity, circuit, rule, worked, errors) in TYPES.items():
            patterns = [add("ErrorPattern", f"{n}_{m}_{i}", errorRule=r, indicates=ind[m])
                        for m, rules in errors.items() for i, r in enumerate(rules, 1)]
            add("QuestionType", n, solutionRule=rule, workedSolution=worked,
                asksFor=ind[quantity], hasErrorPattern=patterns)
            for i, (level, given) in enumerate(NUMERIC[n], 1):
                add("NumericQuestion", f"{n}_{i}", hasType=ind[n], testsConcept=ind[concept],
                    hasCircuit=ind[circuit.replace("Circuit", "Diagram")], difficulty=level,
                    questionText=TEXT[n].format(**given), **{names[k]: float(v) for k, v in given.items()})
        for n, (concept, circuit, level, text, options) in CHOICE.items():
            opts = []
            for i, (label, right, m) in enumerate(options, 1):
                o = add("AnswerOption", f"{n}_{i}", optionText=label, isCorrect=right)
                if m:
                    o.indicates = ind[m]
                opts.append(o)
            add("ChoiceQuestion", n, testsConcept=ind[concept], difficulty=level, questionText=text,
                hasCircuit=ind[circuit], hasOption=opts)
        add_lessons(ind, add, names)
        # OWL has no unique name assumption, so say that named things differ
        AllDifferent(list(ind.values()))
    onto.save(str(path), format="rdfxml")
    return onto


if __name__ == "__main__":
    o = build()
    print("Saved", OUT.name)
    for label, items in [("classes", o.classes()), ("object properties", o.object_properties()),
                         ("data properties", o.data_properties()), ("individuals", o.individuals())]:
        print(f"  {len(list(items))} {label}")
