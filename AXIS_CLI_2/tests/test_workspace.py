import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["AXIS_NO_OPEN"] = "1"

from workspace import creator, finder, handler, naming
from workspace.config import WorkspaceError
from workspace.registry import Registry


class WorkspaceCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._env = mock.patch.dict(os.environ, {"AXIS_PROJECTS_DIR": self.tmp})
        self._env.start()
        self.root = Path(self.tmp)

    def tearDown(self):
        self._env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def proj(self, name="Smart Lamp"):
        return handler.handle_project(f"project create {name}")


class NamingTests(unittest.TestCase):
    def test_index_parsing(self):
        for text, n in [("MK II", 2), ("mkii", 2), ("III", 3), ("4", 4), ("mk 10", 10), ("MK IX", 9)]:
            self.assertEqual(naming.parse_index(text), n)
        for bad in ["MK IIII", "0", "abc", "mk 40", ""]:
            with self.assertRaises(WorkspaceError, msg=bad):
                naming.parse_index(bad)

    def test_labels_and_slugs(self):
        self.assertEqual(naming.mk_label(3), "MK III")
        self.assertEqual(naming.mk_code(1), "MKI")
        self.assertEqual(naming.slugify("Smart Lamp!"), "smart_lamp")
        self.assertEqual(naming.slugify("Multi-Tool  v2"), "multi_tool_v2")
        self.assertEqual(naming.slugify("..."), "")


class ProjectTests(WorkspaceCase):
    def test_create_sets_active_and_builds_folders(self):
        out = self.proj("Smart Lamp")
        self.assertIn("smart_lamp-01-MKI", out)
        for sub in ("src", "docs", "media"):
            self.assertTrue((self.root / "smart_lamp-01" / sub).is_dir())
        self.assertIn("* 01", handler.handle_project("project list"))

    def test_numbers_increment_and_duplicates_rejected(self):
        self.proj("AXIS")
        self.proj("Multitool")
        self.assertIn("02", handler.handle_project("project list"))
        for dup in ["AXIS", "axis", "  axis  ", "axis!"]:
            self.assertIn("already exists", handler.handle_project(f"project create {dup}"), dup)

    def test_bad_names(self):
        self.assertIn("Project error", handler.handle_project("project create ###"))
        self.assertIn("Project error", handler.handle_project("project create " + "x" * 80))

    def test_resolve_by_number_name_prefix_and_ambiguity(self):
        self.proj("Smart Lamp")
        self.proj("Smart Speaker")
        self.proj("Multitool")
        with Registry() as reg:
            self.assertEqual(reg.resolve("3").name, "Multitool")
            self.assertEqual(reg.resolve("multi").name, "Multitool")
            self.assertEqual(reg.resolve("SMART LAMP").name, "Smart Lamp")
            with self.assertRaises(WorkspaceError):
                reg.resolve("smart")  # ambiguous
            with self.assertRaises(WorkspaceError):
                reg.resolve("nonexistent")

    def test_open_switches_active_project(self):
        self.proj("One")
        self.proj("Two")
        handler.handle_project("project open one")
        self.assertIn("one-01", handler.handle_new("new py"))
        handler.handle_project("project open two")
        self.assertIn("two-02", handler.handle_new("new py"))

    def test_forget_keeps_files_and_never_reuses_numbers(self):
        self.proj("Alpha")
        handler.handle_new("new py")
        out = handler.handle_project("project forget alpha")
        self.assertIn("not deleted", out)
        self.assertTrue((self.root / "alpha-01" / "src").is_dir())
        self.assertIn("no active project", handler.handle_new("new py"))  # forgetting clears the active project
        self.proj("Beta")
        self.assertIn("02  Beta", handler.handle_project("project list"))  # number 01 is not reused

    def test_log_hours_and_notes(self):
        self.proj("Lamp")
        self.assertIn("+1.5h", handler.handle_project("project log 1.5h wired servo"))
        self.assertIn("+0.75h", handler.handle_project("project log 45m soldering"))
        self.assertIn("Work session", handler.handle_project("project log 2h"))
        self.assertIn("4.25 hours", handler.handle_project("project show"))
        # "2 mm" is part of the note, not a duration
        out = handler.handle_project("project log 2 mm servo horn fits")
        self.assertNotIn("+", out)
        self.assertIn("between 0 and 24", handler.handle_project("project log 30h too long"))

    def test_components(self):
        self.proj("Lamp")
        self.assertIn("ESP32, servo motor", handler.handle_project("project add ESP32, servo motor"))
        self.assertIn("already listed", handler.handle_project("project add esp32"))
        self.assertIn("ESP32, servo motor", handler.handle_project("project show"))
        self.assertIn("Removed", handler.handle_project("project remove ESP32"))
        self.assertIn("no component", handler.handle_project("project remove ghost"))

    def test_index_change_renames_future_files(self):
        self.proj("Lamp")
        self.assertIn("MK II", handler.handle_project("project index MK II"))
        self.assertIn("lamp-01-MKII.py", handler.handle_new("new py"))
        self.assertIn("isn't a valid index", handler.handle_project("project index banana"))

    def test_usage_for_bare_command(self):
        self.assertIn("project create", handler.handle_project("project"))

    def test_commands_need_an_active_project(self):
        for cmd in ("project log hi", "project add x", "project show"):
            self.assertIn("no active project", handler.handle_project(cmd), cmd)


class FileCreationTests(WorkspaceCase):
    def setUp(self):
        super().setUp()
        self.proj("Smart Lamp")
        handler.handle_project("project add ESP32, servo motor")
        handler.handle_project("project describe A lamp you can talk to")
        handler.handle_project("project log 1.5h wired servo")
        self.d = self.root / "smart_lamp-01"

    def test_python_file_follows_naming_template(self):
        out = handler.handle_new("new py")
        self.assertIn("smart_lamp-01-MKI.py", out)
        text = (self.d / "src" / "smart_lamp-01-MKI.py").read_text()
        self.assertIn("Smart Lamp", text)
        self.assertIn("ESP32, servo motor", text)
        self.assertIn('if __name__ == "__main__"', text)
        compile(text, "t.py", "exec")  # generated file is valid Python

    def test_label_collision_and_no_overwrite(self):
        handler.handle_new("new py")
        (self.d / "src" / "smart_lamp-01-MKI.py").write_text("MY WORK")
        handler.handle_new("new py")
        self.assertEqual((self.d / "src" / "smart_lamp-01-MKI.py").read_text(), "MY WORK")
        self.assertTrue((self.d / "src" / "smart_lamp-01-MKI-2.py").exists())
        handler.handle_new("new py Servo Test")
        self.assertTrue((self.d / "src" / "smart_lamp-01-MKI-servo_test.py").exists())

    def test_text_types_land_in_the_right_folder(self):
        cases = {"md": "docs", "txt": "docs", "html": "src", "json": "", "obj": ""}
        for ext, sub in cases.items():
            handler.handle_new(f"new {ext}")
            self.assertTrue((self.d / sub / f"smart_lamp-01-MKI.{ext}").exists(), ext)
        self.assertEqual((self.d / "smart_lamp-01-MKI.obj").read_text(), "")
        self.assertIn("Time Worked On:** 1.5 hours", (self.d / "docs" / "smart_lamp-01-MKI.md").read_text())

    def test_arduino_sketch_folder_matches_file(self):
        handler.handle_new("new ino")
        sketch = self.d / "src" / "smart_lamp-01-MKI" / "smart_lamp-01-MKI.ino"
        self.assertTrue(sketch.exists())
        self.assertIn("void setup()", sketch.read_text())

    def test_pdf_is_valid_and_uses_the_template(self):
        out = handler.handle_new("new pdf")
        self.assertIn("smart_lamp-01-MKI.pdf", out)
        pdf = self.d / "docs" / "smart_lamp-01-MKI.pdf"
        self.assertEqual(pdf.read_bytes()[:5], b"%PDF-")
        if shutil.which("pdftotext"):
            text = subprocess.run(["pdftotext", str(pdf), "-"], capture_output=True, text=True).stdout
            for expected in ("Smart Lamp", "Project Number", "01", "MK I", "1.5 hours", "ESP32",
                             "servo motor", "A lamp you can talk to", "wired servo"):
                self.assertIn(expected, text)

    def test_pdf_handles_special_characters(self):
        handler.handle_project("project add Resistor <10k> & LED")
        self.assertNotIn("error", handler.handle_new("new pdf").lower())

    def test_docx_is_valid_and_uses_the_template(self):
        import docx
        handler.handle_new("new docx")
        d = docx.Document(str(self.d / "docs" / "smart_lamp-01-MKI.docx"))
        text = "\n".join(p.text for p in d.paragraphs) + "\n".join(
            c.text for t in d.tables for r in t.rows for c in r.cells)
        for expected in ("Smart Lamp", "ESP32", "1.5 hours", "A lamp you can talk to"):
            self.assertIn(expected, text)

    def test_creations_are_logged_as_activity(self):
        handler.handle_new("new py")
        handler.handle_new("new folder images")
        shown = handler.handle_project("project show")
        self.assertIn("Created src/smart_lamp-01-MKI.py", shown)
        self.assertIn("Created folder images", shown)

    def test_folders_nested_and_contained(self):
        self.assertIn("images/raw", handler.handle_new("new folder images/raw"))
        self.assertTrue((self.d / "images" / "raw").is_dir())
        for evil in ("../../escape", "..", "../"):
            self.assertIn("Project error", handler.handle_new(f"new folder {evil}"), evil)
        handler.handle_new("new folder /abs/path")  # absolute path is flattened into the project
        self.assertTrue((self.d / "abs" / "path").is_dir())
        self.assertFalse(Path("/abs").exists())
        self.assertIn("already exists", handler.handle_new("new folder images/raw"))

    def test_target_another_project_with_in(self):
        self.proj("Multitool")
        handler.handle_new("new py helpers in smart lamp")
        self.assertTrue((self.d / "src" / "smart_lamp-01-MKI-helpers.py").exists())
        # 'in' that isn't a project stays part of the label
        handler.handle_new("new py plug in")
        self.assertTrue((self.root / "multitool-02" / "src" / "multitool-02-MKI-plug_in.py").exists())


class NaturalLanguageTests(WorkspaceCase):
    def test_parse_variants(self):
        cases = {
            "make me a python file called utils": ("py", "utils"),
            "create a PDF": ("pdf", None),
            "create a pdf for my project": ("pdf", None),
            "new utils.py": ("py", "utils"),
            "create a word document": ("docx", None),
            "make a markdown file named design notes": ("md", "design notes"),
            "new folder images": ("folder", "images"),
            "make a new directory called raw data": ("folder", "raw data"),
            "create an arduino sketch": ("ino", None),
            "make a python script called utils": ("py", "utils"),
            "new sketch blink": ("ino", "blink"),
            "create a project called Smart Lamp": ("project", "Smart Lamp"),
        }
        for text, expected in cases.items():
            self.assertEqual(handler.parse_new(text), expected, text)

    def test_unknown_or_empty(self):
        with self.assertRaises(WorkspaceError):
            handler.parse_new("make banana")
        with self.assertRaises(WorkspaceError):
            handler.parse_new("new")

    def test_create_project_by_sentence_and_file_by_sentence(self):
        self.assertIn("Created project 01", handler.handle_new("create a project called Smart Lamp"))
        self.assertIn("utils", handler.handle_new("make me a python file called utils"))
        self.assertTrue((self.root / "smart_lamp-01" / "src" / "smart_lamp-01-MKI-utils.py").exists())

    def test_no_active_project_message_is_actionable(self):
        out = handler.handle_new("new py")
        self.assertIn("project create", out)


class FinderTests(WorkspaceCase):
    def setUp(self):
        super().setUp()
        self.proj("Smart Lamp")
        self.proj("Multitool")
        handler.handle_new("new pdf in smart lamp")
        handler.handle_new("new py servo test in smart lamp")
        handler.handle_new("new py servo mount")
        handler.handle_new("new folder servo_images")
        (self.root / "multitool-02" / "src" / ".hidden_servo.py").write_text("x")
        cache = self.root / "multitool-02" / "src" / "__pycache__"
        cache.mkdir()
        (cache / "servo.pyc").write_text("x")

    def test_is_file_search_routing(self):
        self.assertTrue(handler.is_file_search("find file servo"))
        self.assertTrue(handler.is_file_search("Find Folder images"))
        self.assertFalse(handler.is_file_search("find servo notes"))  # plain find stays memory
        self.assertFalse(handler.is_file_search("find"))

    def test_finds_by_partial_name_and_skips_hidden_and_cache(self):
        out = handler.handle_find("find file servo")
        self.assertIn("servo_test", out)
        self.assertIn("servo_mount", out)
        self.assertNotIn(".hidden", out)
        self.assertNotIn("pyc", out)
        self.assertNotIn("servo_images", out)  # that's a folder; kind=file

    def test_kind_filter(self):
        out = handler.handle_find("find folder servo")
        self.assertIn("[folder]", out)
        self.assertNotIn("[file]", out)
        self.assertIn("servo_images/", out)

    def test_locate_finds_both(self):
        out = handler.handle_find("locate servo")
        self.assertIn("[folder]", out)
        self.assertIn("[file]", out)

    def test_scope_to_project(self):
        out = handler.handle_find("find file servo in smart lamp")
        self.assertIn("servo_test", out)
        self.assertNotIn("servo_mount", out)  # that lives in Multitool

    def test_extension_and_word_prefix_matching(self):
        self.assertIn("MKI.pdf", handler.handle_find("find file pdf"))
        (self.root / "multitool-02" / "docs" / "happy.txt").write_text("x")
        self.assertNotIn("happy", handler.handle_find("find file py"))  # 'py' must not match mid-word
        self.assertIn("servo_test", handler.handle_find("find file serv test"))

    def test_exact_name_ranks_first(self):
        (self.root / "multitool-02" / "docs" / "lamp.txt").write_text("x")
        (self.root / "multitool-02" / "docs" / "lamp_driver_notes.txt").write_text("x")
        out = handler.handle_find("find file lamp").splitlines()
        first = next(l for l in out if l.startswith("1."))
        self.assertIn("lamp.txt", first)

    def test_closer_name_beats_longer_name_on_equal_match(self):
        out = handler.handle_find("locate smart lamp").splitlines()
        first = next(l for l in out if l.startswith("1."))
        self.assertIn("[folder] smart_lamp-01/", first)  # the project folder, not a file inside it

    def test_no_match_and_usage(self):
        self.assertIn("Nothing in your projects matches", handler.handle_find("find file zzzqqq"))
        self.assertIn("Usage", handler.handle_find("find file"))

    def test_result_cap_reports_the_rest(self):
        for i in range(20):
            (self.root / "multitool-02" / "media" / f"clip_{i}.txt").write_text("x")
        out = handler.handle_find("find file clip")
        self.assertIn("Found 20 matches", out)
        self.assertIn("5 more", out)

    def test_anywhere_searches_home_and_skips_clutter(self):
        with tempfile.TemporaryDirectory() as home:
            h = Path(home)
            (h / "Documents").mkdir()
            (h / "Documents" / "tax_return_2025.pdf").write_text("x")
            (h / "Library").mkdir()
            (h / "Library" / "tax_cache.db").write_text("x")
            (h / ".config").mkdir()
            (h / ".config" / "tax.conf").write_text("x")
            with mock.patch.object(Path, "home", return_value=h):
                out = handler.handle_find("find file tax anywhere")
        self.assertIn("~/Documents/tax_return_2025.pdf", out)
        self.assertNotIn("tax_cache", out)
        self.assertNotIn("tax.conf", out)

    def test_time_limit_stops_the_walk(self):
        big = self.root / "big"
        for i in range(30):
            (big / f"d{i}").mkdir(parents=True)
            (big / f"d{i}" / "needle.txt").write_text("x")
        real = time.monotonic
        ticks = iter(range(0, 10_000))
        with mock.patch.object(finder.time, "monotonic", side_effect=lambda: next(ticks)):
            matches, total, timed_out = finder.search("needle", big, "file", time_limit=5)
        self.assertTrue(timed_out)
        self.assertLess(total, 30)


if __name__ == "__main__":
    unittest.main()
