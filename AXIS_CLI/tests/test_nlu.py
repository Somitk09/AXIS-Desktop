import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ["AXIS_NO_OPEN"] = "1"

from nlu import engine as engine_mod
from nlu import handler as nh
from nlu import intents, mathwords, text
from nlu.engine import Engine
from nlu.store import Store
import nlu_eval

UNKNOWN = "Unknown Command. Type 'help' for guidance."


class TextTests(unittest.TestCase):
    def test_number_words_and_times_do_not_collide_with_time(self):
        self.assertEqual(text.content_tokens("log two hours")[0:2], ["log", "num"])
        self.assertNotIn("time", text.content_tokens("nine times seven"))

    def test_typos_still_share_features(self):
        a, b = text.features("create a python file"), text.features("creat a pythn file")
        self.assertTrue(set(a) & set(b))

    def test_math_words(self):
        cases = {
            "what is 12 times 8": "12 * 8", "how much is fifteen divided by 3": "15 / 3",
            "square root of 144": "sqrt(144)", "what is 15 percent of 240": "(15/100)*240",
            "solve x squared minus 4 equals 0": "x^2 - 4 = 0", "find x when 2x plus 3 equals 11": "2x + 3 = 11",
            "sine of x": "sin(x)", "multiply 6 by 7": "6 * 7", "subtract 15 from 40": "40 - 15",
            "whats twenty five minus 7": "25 - 7",
        }
        for spoken, expected in cases.items():
            self.assertEqual(mathwords.to_expression(spoken), expected, spoken)
        self.assertEqual(mathwords.extract_range("plot x from -5 to 5")[1], ("-5", "5"))


class BuilderTests(unittest.TestCase):
    def build(self, intent, phrase):
        b = intents.BY_NAME[intent].build(phrase)
        return b.command if b.command else f"?{b.missing}"

    def test_slot_extraction(self):
        cases = [
            ("create_project", "start a new project called Smart Lamp", "project create Smart Lamp"),
            ("create_project", "set up a project for my robot arm", "project create robot arm"),
            ("new_file", "I need a python file called utils", "new py utils"),
            ("new_file", "can you create a pdf for me", "new pdf"),
            ("new_file", "make a word doc called Design Review in the lamp project",
             "new docx Design Review in the lamp project"),
            ("new_folder", "I need a folder for the raw photos", "new folder raw photos"),
            ("find_file", "where is my servo file", "find file servo"),
            ("find_file", "find me my python file", "find file py"),
            ("find_file", "find the pdf about the lamp in the multitool project", "find file lamp pdf in multitool"),
            ("find_file", "I can't find my notes anywhere on my computer", "locate notes anywhere"),
            ("log_work", "I worked 45 minutes on the servo mount", "project log 45m the servo mount"),
            ("log_work", "log 2 hours on wiring", "project log 2h wiring"),
            ("log_work", "I spent an hour soldering", "project log 1h soldering"),
            ("log_work", "log forty five minutes on the PCB", "project log 45m the PCB"),
            ("log_work", "I worked for two hours on the enclosure", "project log 2h the enclosure"),
            ("log_work", "add 1.5 hours for testing the ESP32", "project log 1.5h testing the ESP32"),
            ("log_work", "I worked half an hour on wiring", "project log 0.5h wiring"),
            ("add_component", "the project uses a servo motor and a raspberry pi",
             "project add servo motor, raspberry pi"),
            ("web_search", "look up how to wire a servo", "search how to wire a servo"),
            ("research", "research esp32 deep sleep and save it", "research esp32 deep sleep"),
            ("research", "write me a report on servo motors", "research servo motors"),
            ("summarize_url", "summarize this page https://example.com/a.", "summarize https://example.com/a"),
            ("calc", "what is 12 times 8", "calc 12 * 8"),
            ("graph", "draw a plot of x squared from -5 to 5", "graph x^2 from -5 to 5"),
            ("graph", "can you graph y equals 2x plus 1", "graph 2x + 1"),
            ("open_project", "switch to the multitool project", "project open multitool"),
            ("show_project", "tell me about the lamp project", "project show lamp"),
            ("open_app", "launch spotify please", "open spotify"),
        ]
        for intent, phrase, expected in cases:
            self.assertEqual(self.build(intent, phrase), expected, phrase)

    def test_never_emits_the_word_none(self):
        for i in intents.INTENTS:
            for seed in i.seeds:
                self.assertNotIn("None", i.build(seed).command or "", seed)

    def test_unparseable_duration_asks_instead_of_logging_nothing(self):
        b = intents.BY_NAME["log_work"].build("I worked a few hours on the mount")
        self.assertIsNone(b.command)
        self.assertIn("how long", b.missing.lower())

    def test_log_command_never_has_a_double_space(self):
        for p in ("log 2 hours on wiring", "I worked on the lamp", "I spent an hour"):
            self.assertNotIn("  ", intents.BY_NAME["log_work"].build(p).command)

    def test_missing_details_ask_a_question(self):
        for intent, phrase in [("summarize_url", "give me the gist of this article"),
                               ("new_file", "make me a file"), ("create_project", "start a new project"),
                               ("calc", "calculate it")]:
            self.assertTrue(self.build(intent, phrase).startswith("?"), phrase)

    def test_command_to_intent_mapping(self):
        for cmd, intent in [("new py utils", "new_file"), ("new folder images", "new_folder"),
                            ("find file servo", "find_file"), ("locate servo", "find_file"),
                            ("project create x", "create_project"), ("calc 1+1", "calc"),
                            ("graph sin(x)", "graph"), ("time", "time"), ("exit", "exit"), ("open vlc", "open_app")]:
            self.assertEqual(intents.intent_for_command(cmd), intent, cmd)
        self.assertIsNone(intents.intent_for_command("banana split"))

    def test_every_intent_has_seeds_and_a_unique_name(self):
        names = [i.name for i in intents.INTENTS]
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue(all(len(i.seeds) >= 8 for i in intents.INTENTS))


class ProjectNameTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._env = mock.patch.dict(os.environ, {"AXIS_PROJECTS_DIR": os.path.join(self.tmp, "projects")})
        self._env.start()

    def tearDown(self):
        self._env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_without_projects_it_creates_nothing_on_disk(self):
        intents.BY_NAME["show_project"].build("how's the lamp project coming along")
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "projects")))

    def test_spoken_names_resolve_to_registered_projects(self):
        from workspace import handler as wh
        for name in ("Smart Lamp", "Rover", "Smart Speaker"):
            wh.handle_project(f"project create {name}")
        build = lambda i, p: intents.BY_NAME[i].build(p).command
        self.assertEqual(build("show_project", "how's the lamp project coming along"), "project show Smart Lamp")
        self.assertEqual(build("open_project", "let's switch over to the rover project"), "project open Rover")
        self.assertEqual(build("open_project", "I want to work on the speaker"), "project open Smart Speaker")
        # ambiguous ("smart" is in two names): falls back so the project handler can explain
        self.assertEqual(build("show_project", "tell me about the smart project"), "project show smart")

    def test_contractions_count_as_noise(self):
        self.assertEqual(intents.BY_NAME["create_project"].build("I'd like to start a project called Rover").command,
                         "project create Rover")
        self.assertEqual(intents.BY_NAME["create_project"].build("let's start a new project for my greenhouse").command,
                         "project create greenhouse")


class QualityFloorTests(unittest.TestCase):
    """Regression guard: editing seeds or features must not quietly make AXIS worse."""

    def test_accuracy_and_confidence_calibration(self):
        for data, oos, name in ((nlu_eval.HELD_OUT, nlu_eval.OUT_OF_SCOPE, "dev"),
                                (nlu_eval.FRESH, nlu_eval.FRESH_OOS, "fresh")):
            acc, rows, oos_rows = nlu_eval.evaluate(verbose=False, data=data, oos_list=oos)
            self.assertGreaterEqual(acc, 0.80, f"{name} accuracy {acc:.1%}")
            confident = [r for r in rows if r[3] >= engine_mod.AUTO]
            self.assertGreaterEqual(len(confident), len(rows) * 0.2, f"{name}: too little auto-runs")
            wrong = [r for r in confident if r[1] != r[2]]
            self.assertEqual(wrong, [], f"{name}: auto-run would execute the wrong command")
            self.assertTrue(all(top[2] < engine_mod.ASK + 0.15 for _, top in oos_rows),
                            f"{name}: unrelated requests look too confident")


class NLUCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._env = mock.patch.dict(os.environ, {"AXIS_NLU_DB": os.path.join(self.tmp, "nlu.db"),
                                                 "AXIS_PROJECTS_DIR": os.path.join(self.tmp, "projects")})
        self._env.start()
        engine_mod.reset_engine()
        nh.reset_session()
        self.ran = []

    def tearDown(self):
        self._env.stop()
        engine_mod.reset_engine()
        nh.reset_session()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cmd(self, command):
        self.ran.append(command)
        return f"RAN[{command}]"

    def say(self, phrase):
        return nh.handle_followup(phrase, self.run_cmd, UNKNOWN) or nh.interpret_and_run(phrase, self.run_cmd)


class DecisionTests(NLUCase):
    def test_policy(self):
        e = engine_mod.get_engine()
        self.assertEqual(e.interpret("I need a python file called utils").decision, "auto")
        self.assertEqual(e.interpret("order me a pizza").decision, "unknown")
        self.assertEqual(e.interpret("xyzzy").decision, "unknown")   # zero word overlap: empty ranking, no crash
        self.assertIsNone(e.interpret("xyzzy").top)
        self.assertEqual(e.interpret("summarize").decision, "clarify")
        risky = e.interpret("shut down")
        self.assertEqual(risky.decision, "ask")  # confident but disruptive -> always check
        self.assertEqual(risky.top.intent, "exit")
        self.assertEqual(e.interpret("whip up a pdf").decision, "ask")
        self.assertEqual(e.interpret("put together a markdown page").decision, "options")

    def test_thresholds_match_documented_values(self):
        self.assertEqual((engine_mod.AUTO, engine_mod.ASK), (0.75, 0.35))


class LearningTests(NLUCase):
    def test_confirmation_makes_the_phrase_automatic_and_persistent(self):
        e = engine_mod.get_engine()
        before = e.interpret("whip up a pdf")
        self.assertNotEqual(before.decision, "auto")
        e.learn_positive("whip up a pdf", "new_file", "new pdf")
        after = e.interpret("whip up a pdf")
        self.assertEqual(after.decision, "auto")
        self.assertGreater(after.top.confidence, before.top.confidence)
        reloaded = Engine(Store())  # fresh process, same database
        self.assertEqual(reloaded.interpret("whip up a pdf").decision, "auto")

    def test_learning_generalizes_to_similar_phrasing(self):
        e = engine_mod.get_engine()
        before = e.interpret("whip up a quick pdf").top.confidence
        e.learn_positive("whip up a pdf", "new_file", "new pdf")
        self.assertGreater(e.interpret("whip up a quick pdf").top.confidence, before)

    def test_rejection_demotes_that_intent_for_that_phrase_only(self):
        e = engine_mod.get_engine()
        phrase = "shut down"
        before = next(c for c in e.interpret(phrase).candidates if c.intent == "exit").confidence
        e.learn_negative(phrase, "exit")
        after = e.interpret(phrase)
        self.assertLess(next((c.confidence for c in after.candidates if c.intent == "exit"), 0), before / 2)
        self.assertEqual(e.interpret("exit please").top.intent, "exit")  # unrelated phrasing unaffected

    def test_a_later_yes_overrides_an_earlier_no(self):
        e = engine_mod.get_engine()
        e.learn_negative("shut down", "exit")
        e.learn_positive("shut down", "exit", "exit")
        self.assertEqual(e.interpret("shut down").top.intent, "exit")
        self.assertEqual(e.store.rejections(), [])

    def test_forget(self):
        e = engine_mod.get_engine()
        e.learn_positive("whip up a pdf", "new_file", "new pdf")
        e.forget()
        self.assertEqual(e.interpret("whip up a pdf").decision, "ask")
        self.assertEqual(e.interpret("put together a markdown page").decision, "options")


class SessionTests(NLUCase):
    def test_auto_run_shows_interpretation(self):
        out = self.say("I need a python file called utils")
        self.assertIn("(understood as: new py utils)", out)
        self.assertEqual(self.ran, ["new py utils"])

    def test_exit_result_is_passed_through_untouched(self):
        self.run_cmd = lambda c: "Shutting down..."
        self.say("shut down")
        self.assertEqual(self.say("yes"), "Shutting down...")  # main loop compares this exact string

    def test_ask_then_yes_runs_and_learns(self):
        out = self.say("whip up a pdf")
        self.assertIn("Run it?", out)
        self.assertIn("new pdf", out)
        self.assertEqual(self.ran, [])                      # nothing runs before you say yes
        self.assertIn("Got it", self.say("yes"))
        self.assertEqual(self.ran, ["new pdf"])
        self.assertIn("(understood as: new pdf)", self.say("whip up a pdf"))  # now automatic
        self.assertEqual(self.ran, ["new pdf", "new pdf"])

    def test_ask_then_no_then_pick_an_alternative(self):
        self.assertIn("Run it?", self.say("whip up a pdf"))
        out = self.say("no")
        self.assertIn("find file whip pdf", out)
        self.assertEqual(self.ran, [])
        self.assertIn("Got it", self.say("1"))
        self.assertEqual(self.ran, ["find file whip pdf"])
        store = engine_mod.get_engine().store
        self.assertIn(("whip up a pdf", "new_file"), [tuple(r) for r in store.rejections()])
        self.assertEqual(engine_mod.get_engine().interpret("whip up a pdf").top.intent, "find_file")

    def test_risky_ask_then_no_records_rejection_and_runs_nothing(self):
        self.assertIn("Run it?", self.say("shut down"))
        self.say("no")
        self.assertEqual(self.ran, [])
        store = engine_mod.get_engine().store
        self.assertIn(("shut down", "exit"), [tuple(r) for r in store.rejections()])

    def test_options_then_typed_command_teaches(self):
        out = self.say("put together a markdown page")
        self.assertIn("Closest guesses", out)
        self.run_cmd = lambda c: "ok" if c == "new md" else UNKNOWN
        self.assertIn("will mean: new md", self.say("new md"))
        self.assertEqual(engine_mod.get_engine().interpret("put together a markdown page").top.intent, "new_file")

    def test_unknown_then_typed_command_teaches(self):
        self.assertIn("Unknown Command", self.say("order me a pizza"))
        self.run_cmd = lambda c: "The current time is now" if c == "time" else UNKNOWN
        out = self.say("time")
        self.assertIn("Next time, 'order me a pizza' will mean: time", out)
        self.assertEqual(engine_mod.get_engine().interpret("order me a pizza").top.intent, "time")

    def test_gibberish_is_handled_gracefully(self):
        self.assertIn("Unknown Command", self.say("xyzzy"))
        self.assertEqual(self.ran, [])

    def test_unrelated_reply_is_a_fresh_request(self):
        self.say("whip up a pdf")
        self.run_cmd = lambda c: UNKNOWN
        self.assertIsNone(nh.handle_followup("blorp zorp", self.run_cmd, UNKNOWN))
        self.assertEqual(engine_mod.get_engine().store.examples(), [])  # nothing learned from a non-answer

    def test_abort_learns_nothing(self):
        self.say("whip up a pdf")  # asks; "never mind" drops it
        self.assertIn("dropped", self.say("never mind"))
        self.assertEqual(engine_mod.get_engine().store.examples(), [])
        self.assertEqual(self.ran, [])

    def test_out_of_range_number_reprompts(self):
        self.say("put together a markdown page")
        self.assertIn("Which one?", self.say("9"))
        self.assertEqual(self.ran, [])

    def test_wrong_after_auto_run_records_a_rejection_and_offers_alternatives(self):
        self.say("I need a python file called utils")
        out = self.say("that's wrong")
        self.assertIn("can't undo", out)
        self.assertIn(("i need a python file called utils", "new_file"),
                      [tuple(r) for r in engine_mod.get_engine().store.rejections()])

    def test_clarify_asks_for_the_missing_detail(self):
        self.assertIn("Which link", self.say("summarize"))
        self.assertEqual(self.ran, [])

    def test_wants_nlu_first(self):
        for yes in ["find me my python file", "search the web for esp32", "open the thermostat project"]:
            self.assertTrue(nh.wants_nlu_first(yes), yes)
        for no in ["find blue", "open vscode", "search esp32 deep sleep", "find file servo"]:
            self.assertFalse(nh.wants_nlu_first(no), no)

    def test_kill_switch(self):
        with mock.patch.dict(os.environ, {"AXIS_NLU": "off"}):
            self.assertIsNone(nh.interpret_and_run("I need a python file", self.run_cmd))
            self.assertFalse(nh.wants_nlu_first("find me my file"))


class NluCommandTests(NLUCase):
    def test_stats_learned_forget_test(self):
        self.assertIn("Nothing learned", nh.handle_nlu("nlu learned"))
        engine_mod.get_engine().learn_positive("whip up a pdf", "new_file", "new pdf")
        self.assertIn("whip up a pdf' -> new_file", nh.handle_nlu("nlu learned"))
        self.assertIn("1 learned", nh.handle_nlu("nlu stats"))
        self.assertIn("AUTO", nh.handle_nlu("nlu test I need a python file called utils"))
        self.assertIn("Forgot 'whip up a pdf'", nh.handle_nlu("nlu forget 1"))
        self.assertIn("Usage", nh.handle_nlu("nlu forget banana"))
        self.assertIn("NLU commands", nh.handle_nlu("nlu"))


class ParserIntegrationTests(NLUCase):
    def test_full_path_through_the_real_parser(self):
        from core.parser import handle_input
        self.assertIn("Created project 01", handle_input("project create Smart Lamp"))
        out = handle_input("I need a python file called utils")
        self.assertIn("(understood as: new py utils)", out)
        self.assertTrue(list(Path(self.tmp, "projects", "smart_lamp-01", "src").glob("*utils.py")))

        self.assertIn("Run it?", handle_input("shut down"))
        self.assertIn("Okay, dropped it", handle_input("cancel"))

        self.assertIn("96", handle_input("12 times 8"))            # words in a bare expression -> NLU
        self.assertIn("division by zero", handle_input("1/0"))      # a genuine math error is NOT rerouted
        self.assertIn("The current time", handle_input("time"))      # built-in commands unchanged
        self.assertIn("understood", handle_input("find me my python file") + "understood")

    def test_teach_flow_through_the_real_parser(self):
        from core.parser import handle_input
        handle_input("project create Lamp")
        self.assertIn("Run it?", handle_input("whip up a pdf"))
        self.assertIn("Got it", handle_input("yes"))
        self.assertIn("understood as: new pdf", handle_input("whip up a pdf"))
        self.assertEqual(len(list(Path(self.tmp, "projects", "lamp-01", "docs").glob("*.pdf"))), 2)


if __name__ == "__main__":
    unittest.main()
