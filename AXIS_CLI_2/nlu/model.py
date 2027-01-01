"""Few-shot intent classifier: TF-IDF + nearest-example matching, no training step.

Every example phrase (built-in seeds plus anything AXIS has learned from you) is a
vector. A new phrase is scored against each intent by its closest example, so
adding one confirmed example immediately changes behavior. That is what makes
learning instant and inspectable.

Confidence = (softmax over intent scores) x (absolute match quality). The first
factor is "how clearly does one intent beat the others"; the second stops a
weak-but-unopposed match (e.g. 'sing me a song') from looking certain.
"""
import math

from nlu import text

TEMPERATURE = 0.12   # lower = sharper preference for the best intent
REF_SCORE = 0.55     # a best-match similarity at/above this counts as fully "close"
REJECT_SIM = 0.75    # a past 'no' applies to phrases at least this similar to it
REJECT_PENALTY = 0.35
OOV_WEIGHT = 0.6     # weight of never-seen words (names, topics); <1 = trust them less, but not zero


def _norm(vec):
    length = math.sqrt(sum(v * v for v in vec.values())) or 1.0
    return {k: v / length for k, v in vec.items()}


def _dot(a, b):
    if len(a) > len(b):
        a, b = b, a
    return sum(v * b.get(k, 0.0) for k, v in a.items())


class Model:
    def __init__(self, examples, rejections=(), cues=None):
        """examples: [(phrase, intent)], rejections: [(phrase, intent)],
        cues: optional fn(phrase) -> {intent: bonus} from high-precision patterns (see intents.cue_bonus)"""
        self.cues = cues
        self.examples = list(examples)
        raw = [text.features(p) for p, _ in self.examples]
        n = len(raw)
        df = {}
        for f in raw:
            for k in f:
                df[k] = df.get(k, 0) + 1
        self.idf = {k: math.log((n + 1) / (c + 1)) + 1.0 for k, c in df.items()}
        self.vecs = [self._tfidf(f) for f in raw]
        self.intents = [i for _, i in self.examples]
        self.rejections = [(self.vectorize(p), i) for p, i in rejections]

    def _tfidf(self, feats):
        default_idf = math.log(len(self.examples) + 1) + 1.0  # unseen feature: treat as rare...
        return _norm({k: v * (self.idf[k] if k in self.idf else default_idf * OOV_WEIGHT)  # ...but not decisive
                      for k, v in feats.items()})

    def vectorize(self, phrase):
        return self._tfidf(text.features(phrase))

    def scores(self, phrase):
        """{intent: best similarity 0..1}"""
        q = self.vectorize(phrase)
        best = {}
        for vec, intent in zip(self.vecs, self.intents):
            s = _dot(q, vec)
            if s > best.get(intent, 0.0):
                best[intent] = s
        if self.cues:  # an unmistakable frame ("remind me to ...") adds to the statistical match
            for intent, bonus in self.cues(phrase).items():
                best[intent] = min(1.0, best.get(intent, 0.0) + bonus)
        for vec, intent in self.rejections:  # a previous 'no' for a near-identical phrase
            if intent in best and _dot(q, vec) >= REJECT_SIM:
                best[intent] *= REJECT_PENALTY
        return best

    def rank(self, phrase):
        """[(intent, score, confidence)] best first."""
        scores = self.scores(phrase)
        if not scores:
            return []
        ordered = sorted(scores.items(), key=lambda kv: -kv[1])
        top = ordered[0][1]
        exps = [math.exp((s - top) / TEMPERATURE) for _, s in ordered]
        total = sum(exps)
        out = []
        for (intent, s), e in zip(ordered, exps):
            conf = (e / total) * min(1.0, s / REF_SCORE)
            out.append((intent, s, conf))
        return out
