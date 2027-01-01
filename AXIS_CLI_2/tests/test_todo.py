import os
import shutil
import sys
import tempfile
import unittest
from datetime import date, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ["AXIS_NO_OPEN"] = "1"

from nlu import intents
from workspace import handler as wh
from workspace import todo_handler as th
from workspace.registry import Registry
from workspace.todos import TodoStore, describe_due, fmt_date, parse_add, parse_due

THU = date(2026, 12, 17)  # a Thursday


class DateTests(unittest.TestCase):
    def test_relative_and_weekday_dates(self):
        cases = {"today": THU, "tomorrow": THU + timedelta(1), "fri": date(2026, 12, 18), "friday": date(2026, 12, 18),
                 "thu": date(2026, 12, 24),            # a weekday name means the NEXT one, never today
                 "next week": date(2026, 12, 24), "+3d": date(2026, 12, 20), "3 days": date(2026, 12, 20),
                 "in 2 weeks": date(2026, 12, 31), "weekend": date(2026, 12, 19)}
        for text, expected in cases.items():
            self.assertEqual(parse_due(text, THU), expected, text)

    def test_absolute_dates_and_year_rollover(self):
        self.assertEqual(parse_due("2026-12-25", THU), date(2026, 12, 25))
        self.assertEqual(parse_due("12/20", THU), date(2026, 12, 20))
        self.assertEqual(parse_due("dec 20", THU), date(2026, 12, 20))
        self.assertEqual(parse_due("20 dec", THU), date(2026, 12, 20))
        self.assertEqual(parse_due("1/5", THU), date(2027, 1, 5))        # already past this year -> next year
        for bad in ("banana", "feb 30", "2026-13-01", "", "soon"):
            self.assertIsNone(parse_due(bad, THU), bad)

    def test_due_descriptions_are_platform_independent(self):
        self.assertEqual(describe_due(THU - timedelta(2), THU), ("overdue 2d", "overdue"))
        self.assertEqual(describe_due(THU, THU), ("today", "today"))
        self.assertEqual(describe_due(THU + timedelta(1), THU), ("tomorrow", "soon"))
        self.assertEqual(describe_due(THU + timedelta(4), THU)[0], "Mon 21 Dec")
        self.assertEqual(fmt_date(date(2026, 12, 5)), "Sat 5 Dec")          # no zero-padding flags (%-d breaks Windows)


class ParseAddTests(unittest.TestCase):
    def test_tags_are_extracted(self):
        p = parse_add("order servos !high due friday #lamp", THU)
        self.assertEqual((p.text, p.priority, p.due, p.project), ("order servos", 1, date(2026, 12, 18), "lamp"))
        self.assertTrue(p.explicit_priority)

    def test_priority_forms(self):
        for tag, level in (("!1", 1), ("!urgent", 1), ("!h", 1), ("!low", 3), ("!3", 3), ("!normal", 2)):
            self.assertEqual(parse_add(f"x {tag}", THU).priority, level, tag)
        self.assertFalse(parse_add("x", THU).explicit_priority)

    def test_due_words_only_count_when_they_are_dates(self):
        self.assertEqual(parse_add("stand by me", THU).text, "stand by me")
        self.assertIsNone(parse_add("stand by me", THU).due)
        p = parse_add("wire relay by next week", THU)
        self.assertEqual((p.text, p.due), ("wire relay", date(2026, 12, 24)))
        p = parse_add("buy 3 more servos by friday please", THU)
        self.assertEqual((p.text, p.due), ("buy 3 more servos please", date(2026, 12, 18)))

    def test_at_shorthand_and_cleanup(self):
        p = parse_add("  call dad  @tomorrow !low ", THU)
        self.assertEqual((p.text, p.due, p.priority), ("call dad", THU + timedelta(1), 3))
        self.assertEqual(len(parse_add("x" * 500, THU).text), 200)


class TodoCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._env = mock.patch.dict(os.environ, {"AXIS_PROJECTS_DIR": self.tmp, "AXIS_NO_OPEN": "1"})
        self._env.start()
        self._today = mock.patch.object(th, "_today", return_value=THU)
        self._today.start()

    def tearDown(self):
        self._today.stop()
        self._env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def t(self, text):
        return th.handle_todo(text)


class CommandTests(TodoCase):
    def test_empty_list_guides_you(self):
        self.assertIn("nothing to do", self.t("todo"))

    def test_add_list_done_roundtrip(self):
        wh.handle_project("project create Smart Lamp")
        self.assertIn("Added #1: order servos  [high · due Fri 18 Dec · Smart Lamp]",
                      self.t("todo order servos !high due friday"))
        self.t("todo add wire the relay due today")
        self.t("todo write the readme")
        out = self.t("todo")
        self.assertIn("Smart Lamp (3 open)", out)
        self.assertLess(out.index("order servos"), out.index("wire the relay"))   # high priority first
        self.assertLess(out.index("wire the relay"), out.index("write the readme"))  # then by due date, undated last
        self.assertIn("due today", out)
        self.assertIn("Done #2: wire the relay", self.t("todo done 2"))
        self.assertIn("Done #3: write the readme", self.t("todo done readme"))      # by words
        self.assertIn("Smart Lamp (1 open)", self.t("todo list"))
        self.assertIn("order servos", self.t("todo list"))
        self.assertIn("All clear in Smart Lamp", self.t("todo done 1"))

    def test_bare_todo_text_adds_and_subcommand_words_do_not(self):
        self.assertIn("Added #1: buy solder", self.t("todo buy solder"))
        self.assertIn("Added #2: done soldering", self.t("todo add done soldering"))   # explicit add allows any text

    def test_projects_inbox_and_scopes(self):
        wh.handle_project("project create Smart Lamp")
        wh.handle_project("project create Rover")
        self.t("todo lamp task #lamp")
        self.t("todo rover task")                       # active project = Rover
        self.t("todo loose thought #inbox")
        here = self.t("todo")
        self.assertIn("Rover (1 open)", here)
        self.assertIn("Inbox (1 open)", here)
        self.assertNotIn("lamp task", here)
        allv = self.t("todo list all")
        self.assertIn("lamp task", allv)
        self.assertIn("lamp task", self.t("todo list smart lamp"))
        self.assertNotIn("rover task", self.t("todo list smart lamp"))
        self.assertIn("no project matches", self.t("todo nope #nonexistent"))

    def test_due_filters_overdue_today_week(self):
        self.t("todo late one due 2026-12-10")
        self.t("todo now one due today")
        self.t("todo soon one due +5d")
        self.t("todo far one due +30d")
        self.assertIn("OVERDUE 7d (Thu 10 Dec)", self.t("todo"))
        self.assertIn("1 overdue", self.t("todo"))
        self.assertEqual(self.t("todo list overdue").count("["), 1)
        self.assertIn("now one", self.t("todo list today"))
        week = self.t("todo list week")
        self.assertIn("soon one", week)
        self.assertNotIn("far one", week)

    def test_done_by_words_is_forgiving_and_safe(self):
        self.t("todo wire servo harness")
        self.t("todo order servo motors")
        self.assertIn("Done #1", self.t("todo done the wire harness"))
        self.assertIn("Done #2", self.t("todo done servo"))                  # matches only #2 now
        self.t("todo order servo motors again")
        self.t("todo order servo brackets")
        self.assertIn("matches 2 tasks, use a number", self.t("todo done order servo"))
        self.assertIn("no open task matches", self.t("todo done zebra"))
        self.assertIn("already done", self.t("todo done 1"))

    def test_done_logs_to_project_activity(self):
        wh.handle_project("project create Smart Lamp")
        self.t("todo order servos")
        self.t("todo done 1")
        self.assertIn("Completed task: order servos", wh.handle_project("project show"))

    def test_undone_edit_due_pri(self):
        self.t("todo order servos")
        self.t("todo done 1")
        self.assertIn("Reopened #1", self.t("todo undone 1"))
        self.assertIn("order 6 servos", self.t("todo edit 1 order 6 servos !low due +2d"))
        out = self.t("todo")
        self.assertIn("order 6 servos", out)
        self.assertIn("Sat 19 Dec", out)
        self.assertIn("#1 is due Mon 21 Dec.", self.t("todo due 1 +4d"))
        self.assertIn("Cleared the due date", self.t("todo due 1 none"))
        self.assertIn("couldn't read", self.t("todo due 1 whenever"))
        self.assertIn("#1 is now high priority", self.t("todo pri 1 high"))
        self.assertIn("Usage", self.t("todo pri 1 sideways"))
        self.assertIn("no task numbered #77", self.t("todo edit 77 x"))

    def test_remove_clear_and_undo_restore_whole_batches(self):
        for name in ("a one", "b two", "c three"):
            self.t(f"todo {name}")
        self.t("todo done 1 2")
        self.assertIn("Removed #3", self.t("todo rm 3"))
        self.assertNotIn("c three", self.t("todo list all"))
        self.assertIn("#3 c three", self.t("todo undo"))
        self.assertIn("Cleared 2 completed", self.t("todo clear"))
        self.assertIn("Nothing completed", self.t("todo list done"))
        restored = self.t("todo undo")
        self.assertIn("#1 a one", restored)
        self.assertIn("#2 b two", restored)                  # one undo brings the whole clear back
        self.assertIn("Nothing to undo", self.t("todo undo"))

    def test_forgetting_a_project_keeps_its_tasks_in_the_inbox(self):
        wh.handle_project("project create Smart Lamp")
        self.t("todo keep me")
        wh.handle_project("project forget smart lamp")
        self.assertIn("Inbox (1 open)", self.t("todo list all"))
        self.assertIn("keep me", self.t("todo"))

    def test_aliases_and_help(self):
        self.assertIn("Added", th.handle_todo("tasks add x"))
        self.assertIn("To-do commands", self.t("todo help"))
        self.assertIn("What's the task", self.t("todo add"))

    def test_text_is_stored_not_executed(self):
        self.t("todo Robert'); DROP TABLE todos;--")
        self.assertIn("DROP TABLE", self.t("todo"))
        with Registry() as reg:
            self.assertEqual(len(TodoStore(reg).list()), 1)


class NluTodoTests(unittest.TestCase):
    def build(self, intent, phrase):
        b = intents.BY_NAME[intent].build(phrase)
        return b.command if b.command else f"?{b.missing}"

    def test_add_extraction(self):
        cases = {
            "add buy servo motors to my to-do list": "todo add buy servo motors",
            "remind me to order the relay board by friday": "todo add order the relay board by friday",
            "todo: write the readme": "todo add write the readme",
            "I need to remember to charge the battery pack": "todo add charge the battery pack",
            "note to self, test the enclosure fit": "todo add test the enclosure fit",
            "don't let me forget to email the vendor": "todo add email the vendor",
            "put re-solder the antenna on my task list": "todo add re-solder the antenna",
        }
        for phrase, expected in cases.items():
            self.assertEqual(self.build("add_todo", phrase), expected, phrase)

    def test_list_extraction(self):
        cases = {"what's due today": "todo list today", "anything overdue?": "todo list overdue",
                 "what tasks are due this week": "todo list week", "show me everything on my task list": "todo list all",
                 "show my tasks": "todo list", "what have I finished": "todo list done"}
        for phrase, expected in cases.items():
            self.assertEqual(self.build("list_todos", phrase), expected, phrase)

    def test_complete_extraction(self):
        cases = {"mark order servos as done": "todo done order servos", "mark task 3 as complete": "todo done 3",
                 "I finished the wiring": "todo done the wiring", "tick off the relay task": "todo done the relay task",
                 "the schematic review is done": "todo done the schematic review"}
        for phrase, expected in cases.items():
            self.assertEqual(self.build("complete_todo", phrase), expected, phrase)
        self.assertTrue(self.build("add_todo", "add a todo").startswith("?"))      # no task text: asks for it

    def test_cues_fire_on_frames_not_on_ordinary_requests(self):
        for phrase, intent in [("remind me to call mom", "add_todo"), ("remember to back up the firmware", "add_todo"),
                               ("mark the bom review as complete", "complete_todo"), ("show my todos for today", "list_todos")]:
            self.assertIn(intent, intents.cue_bonus(phrase), phrase)
        for phrase in ["add an esp32 to the components", "show me my projects", "what time is it", "how much is 3 times 4",
                       "what's left on the battery", "what have I finished", "what's the weather", "make a pdf"]:
            self.assertEqual({k for k in intents.cue_bonus(phrase) if k.endswith("todo") or k.endswith("todos")}, set(), phrase)

    def test_commands_map_back_to_intents_for_teaching(self):
        for cmd, intent in [("todo", "list_todos"), ("todo list all", "list_todos"), ("tasks", "list_todos"),
                            ("todo done 3", "complete_todo"), ("todo add x", "add_todo"), ("todo order servos", "add_todo")]:
            self.assertEqual(intents.intent_for_command(cmd), intent, cmd)
        for cmd in ("todo rm 3", "todo undo", "todo edit 1 x", "todo clear"):
            self.assertIsNone(intents.intent_for_command(cmd), cmd)   # never teach "add" from a remove/undo

    def test_end_to_end_natural_phrases_through_the_real_parser(self):
        tmp = tempfile.mkdtemp()
        env = mock.patch.dict(os.environ, {"AXIS_PROJECTS_DIR": tmp, "AXIS_NLU_DB": tmp + "/n.db", "AXIS_NO_OPEN": "1"})
        env.start()
        try:
            import core.parser
            from core.parser import handle_input
            from nlu import engine as engine_mod, handler as nh
            engine_mod.reset_engine()
            nh.reset_session()
            out = handle_input("remind me to order servos by friday")
            self.assertIn("(understood as: todo add order servos by friday)", out)
            self.assertIn("Added #1: order servos", out)
            self.assertIn("order servos", handle_input("what's on my to-do list"))
            self.assertIn("Done #1", handle_input("mark order servos as done"))
        finally:
            env.stop()
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
