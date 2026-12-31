import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["AXIS_NO_OPEN"] = "1"

from mathtools import algebra, calc, graph, handler
from mathtools.calc import CalcError


class CalcTests(unittest.TestCase):
    def test_basic_arithmetic(self):
        self.assertEqual(calc.calculate("2+2"), "4")
        self.assertEqual(calc.calculate("2^10"), "1024")
        self.assertEqual(calc.calculate("10/4"), "2.5")
        self.assertEqual(calc.calculate("0.1+0.2"), "0.3")

    def test_functions_and_constants(self):
        self.assertEqual(calc.calculate("sqrt(144)"), "12")
        self.assertEqual(calc.calculate("sin(pi/2)"), "1")
        self.assertEqual(calc.calculate("factorial(10)"), "3628800")

    def test_ans_remembers_last_result(self):
        calc.calculate("6*7")
        self.assertEqual(calc.calculate("ans+8"), "50")

    def test_rejects_unsafe_input(self):
        for bad in ["__import__('os').system('ls')", "open('x')", "(1).__class__",
                    "'a'*5", "[1,2]", "lambda: 1", "x+1"]:
            with self.assertRaises(CalcError, msg=bad):
                calc.calculate(bad)

    def test_resource_guards(self):
        with self.assertRaises(CalcError):
            calc.calculate("9**9**9")
        with self.assertRaises(CalcError):
            calc.calculate("factorial(100000)")
        with self.assertRaises(CalcError):
            calc.calculate("1/0")


class AlgebraTests(unittest.TestCase):
    def test_solve(self):
        out = algebra.solve("x^2 - 4 = 0")
        self.assertIn("x = -2", out)
        self.assertIn("x = 2", out)
        self.assertEqual(algebra.solve("2x + 3 = 11"), "x = 4")

    def test_diff_integrate_simplify(self):
        self.assertIn("3*x^2 + cos(x)", algebra.diff("x^3 + sin(x)"))
        self.assertEqual(algebra.integrate("x^2 from 0 to 3"), "9")
        self.assertIn("x^3/3", algebra.integrate("x^2"))
        self.assertEqual(algebra.simplify("(x^2-1)/(x-1)"), "x + 1")

    def test_rejects_unsafe_input(self):
        for bad in ["__import__('os').system('ls')", "foo(x)=1", "x.__class__", "x; y"]:
            with self.assertRaises(CalcError, msg=bad):
                algebra.solve(bad)


class GraphTests(unittest.TestCase):
    def setUp(self):
        self._orig = graph.GRAPH_DIR
        self._tmp = tempfile.TemporaryDirectory()
        graph.GRAPH_DIR = self._tmp.name

    def tearDown(self):
        graph.GRAPH_DIR = self._orig
        self._tmp.cleanup()

    def _pngs(self):
        return [f for f in os.listdir(self._tmp.name) if f.endswith(".png")]

    def test_graph_creates_png(self):
        self.assertIn("Saved", graph.graph_functions("sin(x), cos(x) from -2*pi to 2*pi"))
        self.assertEqual(len(self._pngs()), 1)

    def test_commas_inside_function_calls_not_split(self):
        self.assertEqual(graph._split_top_level("max(x,1), x^2"), ["max(x,1)", "x^2"])

    def test_asymptotes_and_y_equals_prefix(self):
        graph.graph_functions("y = tan(x) from -5 to 5")
        graph.graph_functions("1/x from -5 to 5")
        self.assertEqual(len(self._pngs()), 2)

    def test_data_charts(self):
        graph.plot_values("3 1 4 1 5 9")
        graph.bar_values("5, 3, 8")
        self.assertEqual(len(self._pngs()), 2)

    def test_bad_input(self):
        for bad in ["sqrt(x) from -5 to -1", "x from 5 to 1", "foo(x)"]:
            with self.assertRaises(CalcError, msg=bad):
                graph.graph_functions(bad)
        with self.assertRaises(CalcError):
            graph.plot_values("a b c")


class HandlerTests(unittest.TestCase):
    def test_usage_when_no_args(self):
        self.assertTrue(handler.handle_calc("calc").startswith("Usage:"))

    def test_errors_are_strings_not_exceptions(self):
        self.assertTrue(handler.handle_calc("calc 1/0").startswith("Math error"))
        self.assertTrue(handler.handle_solve("solve __import__").startswith("Math error"))

    def test_bare_expression(self):
        self.assertTrue(handler.looks_like_math("(3+4)*5"))
        self.assertFalse(handler.looks_like_math("hello"))
        self.assertEqual(handler.handle_bare_expression("(3+4)*5"), "35")


if __name__ == "__main__":
    unittest.main()
