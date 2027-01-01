"""Conversation layer between the parser and the NLU engine.

Flow for a sentence the normal parser doesn't recognize:
  interpret -> auto-run | ask "did you mean ...?" | offer options | admit it's lost
and the NEXT thing you type may be an answer (yes / no / a number / a command),
which is how AXIS learns. Nothing is learned without your say-so.
"""
import os
import re

from nlu import intents, text
from nlu.engine import ALT_MIN, ASK, AUTO, get_engine

_state = {"pending": None, "last_auto": None, "last": None}

AFFIRM = {"yes", "y", "yeah", "yep", "yup", "sure", "ok", "okay", "correct", "right", "do it", "go ahead",
          "yes please", "please do", "exactly", "that's right", "thats right", "yea"}
NEGATE = {"no", "n", "nope", "nah", "not that", "no thanks", "wrong", "no that's wrong", "nope not that"}
ABORT = {"cancel", "never mind", "nevermind", "forget it", "skip", "drop it", "ignore"}
WRONG = {"wrong", "that was wrong", "that's wrong", "thats wrong", "not what i meant", "that's not what i meant",
         "thats not what i meant", "wrong command", "that was the wrong thing", "no that's wrong"}
NL_LEAD = {"find", "search"}
NL_SECOND = {"me", "my", "the", "a", "an", "some", "that", "this", "all", "where", "please", "for"}


def enabled():
    return os.environ.get("AXIS_NLU", "on").lower() != "off"


def reset_session():
    _state["pending"] = None
    _state["last_auto"] = None
    _state["last"] = None


def current_prompt():
    """The question AXIS is waiting on, as clickable options for a GUI: {kind, phrase, command, options}."""
    pending = _state["pending"]
    if not pending:
        return None
    cands = pending["candidates"]
    if pending["kind"] == "confirm":
        return {"kind": "confirm", "phrase": pending["phrase"], "command": cands[0].command,
                "options": [("yes", "Yes"), ("no", "No")]}
    options = [(str(i), c.command) for i, c in enumerate(cands, 1)]
    return {"kind": "choose", "phrase": pending["phrase"], "command": None,
            "options": options + [("cancel", "Cancel")] if options else []}


def last_interpretation():
    """How the most recent free-form sentence was understood (None until one has been)."""
    return _state["last"]


def _key(reply):
    return re.sub(r"[^\w\s']", "", reply.lower()).strip()


def wants_nlu_first(user_input):
    """Natural sentences whose first word is ALSO a built-in command ('find me my python file',
    'search the web for ...', 'open the lamp project') would be mis-parsed by the keyword route."""
    if not enabled():
        return False
    words = user_input.lower().split()
    if len(words) < 3:
        return False
    if words[0] in NL_LEAD and words[1] in NL_SECOND:
        return True
    return words[0] in ("open", "close") and words[-1].strip("?.!") == "project"


# ---------------------------------------------------------------- rendering
def _pct(c):
    return f"{round(c.confidence * 100)}%"


def _fmt(command, result, learned=False):
    if result == "Shutting down...":  # main loop checks for this exact string
        return result
    note = "\n(Got it. I'll remember that phrasing.)" if learned else ""
    return f"(understood as: {command})\n{result}{note}"


def _options_text(cands):
    lines = [f"  {i}. {c.command}   ({c.desc})" for i, c in enumerate(cands, 1)]
    return "\n".join(lines)


# --------------------------------------------------------- main entry points
def interpret_and_run(user_input, run):
    """Interpret a free-form sentence. `run(command)` executes a normal AXIS command."""
    if not enabled():
        return None
    engine = get_engine()
    interp = engine.interpret(user_input)
    top = interp.top
    _state["pending"] = None
    _state["last"] = {"phrase": user_input, "decision": interp.decision,
                      "confidence": top.confidence if top else 0.0,
                      "intent": top.intent if top else None, "command": top.command if top else None}

    if interp.decision == "auto":
        result = run(top.command)
        _state["last_auto"] = {"phrase": user_input, "intent": top.intent, "command": top.command}
        return _fmt(top.command, result)

    if interp.decision == "clarify":
        return top.missing

    if interp.decision == "ask":
        alts = [c for c in interp.candidates[1:] if c.command and c.confidence >= ALT_MIN]
        _state["pending"] = {"kind": "confirm", "phrase": user_input, "candidates": [top] + alts, "rejected": None}
        why = "That one shuts things down, so I always check first." if top.risky else f"I'm {_pct(top)} sure."
        return f"{why} Did you mean:\n  {top.command}   ({top.desc})\nRun it? (yes / no)"

    options = [c for c in interp.candidates if c.command and c.confidence >= ALT_MIN][:3]
    if interp.decision == "options" and options:
        _state["pending"] = {"kind": "choose", "phrase": user_input, "candidates": options, "rejected": None}
        return ("I'm not sure what you meant. Closest guesses:\n" + _options_text(options) +
                "\nReply with a number, or type the command you meant and I'll learn it.")

    _state["pending"] = {"kind": "choose", "phrase": user_input, "candidates": [], "rejected": None}
    return ("Unknown Command. Type 'help' for guidance.\n"
            "(If you type the command you meant right now, I'll learn that phrasing.)")


def _accept(pending, index, run):
    engine = get_engine()
    cand = pending["candidates"][index]
    result = run(cand.command)
    engine.learn_positive(pending["phrase"], cand.intent, cand.command)
    if pending.get("rejected"):
        engine.learn_negative(pending["phrase"], pending["rejected"])
    return _fmt(cand.command, result, learned=True)


def handle_followup(user_input, run, unknown):
    """Handle a reply to AXIS's last question. Returns text, or None if the input is a fresh request."""
    key = _key(user_input)
    pending = _state["pending"]

    if pending is None:
        last = _state["last_auto"]
        if last and key in WRONG:
            engine = get_engine()
            engine.learn_negative(last["phrase"], last["intent"])
            interp = engine.interpret(last["phrase"])
            alts = [c for c in interp.candidates
                    if c.command and c.intent != last["intent"] and c.confidence >= ALT_MIN][:3]
            _state["last_auto"] = None
            _state["pending"] = {"kind": "choose", "phrase": last["phrase"], "candidates": alts,
                                 "rejected": last["intent"]}
            lead = ("Sorry about that. I can't undo what already ran, but I won't make that mistake with "
                    "that phrasing again.")
            if alts:
                return lead + " What did you mean?\n" + _options_text(alts) + \
                    "\nReply with a number, or type the command you meant."
            return lead + " Type the command you meant and I'll learn it."
        return None

    _state["pending"] = None
    if key in ABORT:
        return "Okay, dropped it."
    engine = get_engine()

    if pending["kind"] == "confirm":
        if key in AFFIRM:
            return _accept(pending, 0, run)
        if key in NEGATE:
            top = pending["candidates"][0]
            engine.learn_negative(pending["phrase"], top.intent)
            alts = pending["candidates"][1:4]
            if alts:
                _state["pending"] = {"kind": "choose", "phrase": pending["phrase"], "candidates": alts,
                                     "rejected": top.intent}
                return "Okay, not that. Maybe one of these?\n" + _options_text(alts) + \
                    "\nReply with a number, or type the command you meant and I'll learn it."
            _state["pending"] = {"kind": "choose", "phrase": pending["phrase"], "candidates": [],
                                 "rejected": top.intent}
            return "Okay, not that. Type the command you meant and I'll learn it for next time."

    if pending["kind"] == "choose":
        cands = pending["candidates"]
        if key.isdigit() and 1 <= int(key) <= len(cands):
            return _accept(pending, int(key) - 1, run)
        if key in AFFIRM and len(cands) == 1:
            return _accept(pending, 0, run)
        if (key.isdigit() or key in AFFIRM) and cands:
            _state["pending"] = pending
            return f"Which one? Reply with a number from 1 to {len(cands)}, or type the command."

    # anything else: if it's a real command, run it and learn "phrase -> that command"
    result = run(user_input)
    if result != unknown:
        intent = intents.intent_for_command(user_input)
        if intent:
            engine.learn_positive(pending["phrase"], intent, user_input.strip())
            if pending.get("rejected") and pending["rejected"] != intent:
                engine.learn_negative(pending["phrase"], pending["rejected"])
            return f"{result}\n(Got it. Next time, '{pending['phrase']}' will mean: {user_input.strip()})"
        return result
    return None  # not an answer: treat it as a brand-new request


# ------------------------------------------------------------ `nlu` command
NLU_USAGE = """NLU commands:
  nlu stats               what I know and how I decide
  nlu learned             phrases I've learned from you
  nlu forget <n>|all      unlearn one phrase (by number) or everything
  nlu test <sentence>     show how I'd interpret a sentence (without running it)"""


def handle_nlu(raw):
    parts = raw.strip().split(None, 2)
    sub = parts[1].lower() if len(parts) > 1 else ""
    rest = parts[2].strip() if len(parts) > 2 else ""
    engine = get_engine()

    if sub == "stats":
        learned, rejected = engine.store.counts()
        seeds = sum(len(i.seeds) for i in intents.INTENTS)
        return (f"NLU: {len(intents.INTENTS)} intents, {seeds} built-in phrasings, {learned} learned from you, "
                f"{rejected} corrections.\nI run things on my own at {AUTO:.0%}+ confidence, ask between "
                f"{ASK:.0%} and {AUTO:.0%}, and suggest options below that.")
    if sub == "learned":
        rows = engine.store.learned(15)
        if not rows:
            return "Nothing learned yet. Say things naturally; when I ask, your answers teach me."
        return "Learned phrasings (newest first):\n" + "\n".join(
            f"  {n}. '{p}' -> {i}" + (f" (x{c})" if c > 1 else "") for n, (_, p, i, c) in enumerate(rows, 1))
    if sub == "forget":
        if rest.lower() == "all":
            return f"Forgot everything I'd learned ({engine.forget()} entries)."
        if rest.isdigit():
            rows = engine.store.learned(15)
            if 1 <= int(rest) <= len(rows):
                engine.forget(rows[int(rest) - 1][0])
                return f"Forgot '{rows[int(rest) - 1][1]}'."
        return "Usage: nlu forget <number from 'nlu learned'> | all"
    if sub == "test":
        if not rest:
            return "Usage: nlu test <sentence>"
        interp = engine.interpret(rest)
        lines = [f"'{rest}' -> {interp.decision.upper()}"]
        for c in [c for c in interp.candidates[:3] if c.confidence >= 0.01] or interp.candidates[:1]:
            detail = c.command or f"(needs: {c.missing})"
            lines.append(f"  {c.confidence:4.0%}  {c.intent:14} {detail}")
        return "\n".join(lines)
    return NLU_USAGE
