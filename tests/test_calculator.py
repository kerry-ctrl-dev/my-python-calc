import csv
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from calc import (
    MAX_EXPRESSION_LENGTH,
    ModernCalculator,
    export_history_to_csv,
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
        self.assertEqual(self.calculator._evaluate_expression_value("2(3+4)"), 14)
        self.assertEqual(self.calculator._evaluate_expression_value("(2+1)(3+1)"), 12)
        self.assertAlmostEqual(self.calculator._evaluate_expression_value("2π"), 2 * math.pi)
        self.assertAlmostEqual(self.calculator._evaluate_expression_value("2sin(30)"), 1)
        self.assertEqual(self.calculator._evaluate_expression_value("ln(e)"), 1)
        self.assertEqual(self.calculator._evaluate_expression_value("log(1000)"), 3)
        self.assertEqual(self.calculator._evaluate_expression_value("factorial(5)"), 120)

    def test_percent_is_a_postfix_fraction_conversion(self):
        self.assertAlmostEqual(self.calculator._evaluate_expression_value("50%"), 0.5)
        self.assertAlmostEqual(self.calculator._evaluate_expression_value("200+10%"), 200.1)
        self.assertAlmostEqual(self.calculator._evaluate_expression_value("50%2"), 1)
        self.assertAlmostEqual(self.calculator._evaluate_expression_value("(25+25)%"), 0.5)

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

    def test_invalid_syntax_and_division_by_zero_raise_specific_errors(self):
        with self.assertRaises(SyntaxError):
            self.calculator._evaluate_expression_value("2+*3")
        with self.assertRaises(ZeroDivisionError):
            self.calculator._evaluate_expression_value("10÷0")

    def test_calculation_errors_have_readable_messages(self):
        self.assertEqual(
            ModernCalculator._friendly_error_message(ZeroDivisionError()),
            "Cannot divide by zero"
        )
        self.assertEqual(
            ModernCalculator._friendly_error_message(ValueError("math domain error")),
            "Function input is out of range"
        )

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

    def test_csv_export_writes_header_and_entries_in_chronological_order(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.csv"
            entries = [("1+1", "2"), ('log("a,b")', "invalid")]

            export_history_to_csv(path, entries)

            with path.open(encoding="utf-8", newline="") as history_file:
                self.assertEqual(
                    list(csv.reader(history_file)),
                    [["Expression", "Result"], *[list(entry) for entry in entries]]
                )

    def test_history_save_failure_is_reported(self):
        class PersistenceHarness:
            history_path = Path("unused-history.json")
            calculation_history = []

        with (
            patch("calc.save_history", side_effect=OSError("disk full")),
            patch("calc.logging.exception"),
            patch("calc.messagebox.showerror") as show_error
        ):
            ModernCalculator._persist_history(PersistenceHarness())

        show_error.assert_called_once()
        self.assertEqual(show_error.call_args.args[0], "Could not save history")

    def test_clear_history_cancel_keeps_entries_and_does_not_save(self):
        harness = type("HistoryHarness", (), {})()
        harness.calculation_history = [("1+1", "2")]
        harness._persist_history = Mock()
        harness.refresh_history_window = Mock()

        with patch("calc.messagebox.askyesno", return_value=False) as confirm:
            ModernCalculator.clear_history(harness)

        confirm.assert_called_once()
        self.assertEqual(harness.calculation_history, [("1+1", "2")])
        harness._persist_history.assert_not_called()
        harness.refresh_history_window.assert_not_called()

    def test_clear_history_confirmation_removes_and_saves_entries(self):
        harness = type("HistoryHarness", (), {})()
        harness.calculation_history = [("1+1", "2")]
        harness._persist_history = Mock()
        harness.refresh_history_window = Mock()

        with patch("calc.messagebox.askyesno", return_value=True):
            ModernCalculator.clear_history(harness)

        self.assertEqual(harness.calculation_history, [])
        harness._persist_history.assert_called_once()
        harness.refresh_history_window.assert_called_once()


if __name__ == "__main__":
    unittest.main()
