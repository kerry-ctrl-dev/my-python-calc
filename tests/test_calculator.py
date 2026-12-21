import tempfile
import unittest
from pathlib import Path

from calc import (
    MAX_EXPRESSION_LENGTH,
    ModernCalculator,
    load_history,
    save_history,
)


class EvaluatorHarness:
    angle_mode = "DEG"
    _trig_func = ModernCalculator._trig_func
    _factorial = staticmethod(ModernCalculator._factorial)
    _evaluate_expression_value = ModernCalculator._evaluate_expression_value


class CalculatorMathTests(unittest.TestCase):
    def setUp(self):
        self.calculator = EvaluatorHarness()

    def test_arithmetic_and_scientific_functions(self):
        self.assertEqual(self.calculator._evaluate_expression_value("2+3×4"), 14)
        self.assertEqual(self.calculator._evaluate_expression_value("√(81)"), 9)
        self.assertEqual(self.calculator._evaluate_expression_value("2^10"), 1024)
        self.assertEqual(self.calculator._evaluate_expression_value("ln(e)"), 1)
        self.assertEqual(self.calculator._evaluate_expression_value("log(1000)"), 3)
        self.assertEqual(self.calculator._evaluate_expression_value("factorial(5)"), 120)

    def test_trigonometric_functions_respect_angle_mode(self):
        self.assertAlmostEqual(self.calculator._evaluate_expression_value("sin(30)"), 0.5)
        self.assertAlmostEqual(self.calculator._evaluate_expression_value("asin(0.5)"), 30)

        self.calculator.angle_mode = "RAD"
        self.assertAlmostEqual(
            self.calculator._evaluate_expression_value("atan(1)"),
            0.7853981633974483
        )

    def test_rejects_unsafe_or_unbounded_expressions(self):
        with self.assertRaises(ValueError):
            self.calculator._evaluate_expression_value("__import__('os')")
        with self.assertRaises(ValueError):
            self.calculator._evaluate_expression_value("1" * (MAX_EXPRESSION_LENGTH + 1))
        with self.assertRaises(ValueError):
            self.calculator._evaluate_expression_value("(" * 33 + "1" + ")" * 33)
        with self.assertRaises(OverflowError):
            self.calculator._evaluate_expression_value("2^1001")
        with self.assertRaises(OverflowError):
            self.calculator._evaluate_expression_value("10^101")
        with self.assertRaises(ValueError):
            self.calculator._evaluate_expression_value("factorial(5.5)")

    def test_factorial_button_wraps_the_trailing_number(self):
        self.calculator.current_expression = "3+5"
        self.calculator.result_displayed = False
        self.calculator.update_display = lambda _text: None

        ModernCalculator.apply_factorial(self.calculator)

        self.assertEqual(self.calculator.current_expression, "3+factorial(5)")


class HistoryPersistenceTests(unittest.TestCase):
    def test_history_round_trips_and_keeps_only_recent_entries(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "state" / "history.json"
            entries = [(str(number), str(number * 2)) for number in range(60)]

            save_history(path, entries)

            self.assertEqual(load_history(path), entries[-50:])

    def test_missing_history_starts_empty_and_invalid_history_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.json"
            self.assertEqual(load_history(path), [])

            path.write_text('{"unexpected": "object"}', encoding="utf-8")
            with self.assertRaises(ValueError):
                load_history(path)


if __name__ == "__main__":
    unittest.main()
