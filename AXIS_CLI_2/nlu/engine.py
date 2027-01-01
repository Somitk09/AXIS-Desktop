"""The NLU engine: phrase in -> ranked interpretations + a decision out.

Decision policy (thresholds are tunable via env vars):
  confidence >= AUTO                 run it            ("auto")
  ASK <= confidence < AUTO           check first       ("ask")
  OPTIONS <= confidence < ASK        offer choices     ("options")
  below OPTIONS                      admit it, invite teaching ("unknown")
  a risky intent (exit, close app)   always check      ("ask")
  a needed detail is missing         ask for it        ("clarify")
"""
import os
from dataclasses import dataclass, field
from typing import List, Optional

from nlu import intents, text
from nlu.model import Model
from nlu.store import Store

AUTO = float(os.environ.get("AXIS_NLU_AUTO", 0.75))
ASK = float(os.environ.get("AXIS_NLU_ASK", 0.35))
OPTIONS = float(os.environ.get("AXIS_NLU_OPTIONS", 0.20))
ALT_MIN = float(os.environ.get("AXIS_NLU_ALT_MIN", 0.10))  # weaker guesses aren't worth offering
MAX_CANDIDATES = 4


@dataclass
class Candidate:
    intent: str
    desc: str
    score: float
    confidence: float
    command: Optional[str]
    missing: Optional[str]
    risky: bool


@dataclass
class Interpretation:
    phrase: str
    candidates: List[Candidate] = field(default_factory=list)
    decision: str = "unknown"

    @property
    def top(self):
        return self.candidates[0] if self.candidates else None


class Engine:
    def __init__(self, store=None):
        self.store = store or Store()
        self._model = None
        self._learned_commands = {}

    # ------------------------------------------------------------- model
    def _build(self):
        examples = [(p, i.name) for i in intents.INTENTS for p in i.seeds]
        learned = self.store.examples()
        examples += [(p, intent) for p, intent, _, _ in learned]
        self._learned_commands = {text.normalize(p): c for p, _, c, _ in learned if c}
        self._model = Model(examples, self.store.rejections(), cues=intents.cue_bonus)

    @property
    def model(self):
        if self._model is None:
            self._build()
        return self._model

    def invalidate(self):
        self._model = None

    # ------------------------------------------------------- interpreting
    def interpret(self, phrase):
        ranked = self.model.rank(phrase)
        cands = []
        for intent_name, score, conf in ranked[:MAX_CANDIDATES]:
            intent = intents.BY_NAME[intent_name]
            built = intent.build(phrase)
            command = built.command
            if command is None and intent_name and text.normalize(phrase) in self._learned_commands:
                command = self._learned_commands[text.normalize(phrase)]
            cands.append(Candidate(intent_name, intent.desc, score, conf, command,
                                   None if command else built.missing, intent.risky))
        result = Interpretation(phrase, cands)
        result.decision = self._decide(cands)
        return result

    @staticmethod
    def _decide(cands):
        if not cands:
            return "unknown"
        top = cands[0]
        if top.confidence >= ASK and top.command is None:
            return "clarify"
        if top.confidence >= AUTO and not top.risky:
            return "auto"
        if top.confidence >= ASK:
            return "ask"
        if top.confidence >= OPTIONS and any(c.command for c in cands):
            return "options"
        return "unknown"

    # ----------------------------------------------------------- learning
    def learn_positive(self, phrase, intent, command=None):
        self.store.add_example(phrase, intent, command)
        self.invalidate()

    def learn_negative(self, phrase, intent):
        self.store.add_rejection(phrase, intent)
        self.invalidate()

    def forget(self, row_id=None):
        n = self.store.forget(row_id)
        self.invalidate()
        return n


_engine = None


def get_engine():
    global _engine
    if _engine is None:
        _engine = Engine()
    return _engine


def reset_engine():
    global _engine
    _engine = None
