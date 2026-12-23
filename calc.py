import ast
import csv
import json
import logging
import math
import os
import re
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from app_settings import AppSettings, load_app_settings, settings_file_path, user_data_directory
from assistant_ui import AssistantWindow

# --- APPEARANCE & THEME CONFIGURATION ---
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

HISTORY_LIMIT = 50
MAX_EXPRESSION_LENGTH = 256
MAX_EXPRESSION_DEPTH = 32
MAX_RESULT_MAGNITUDE = 1e100
MAX_EXPONENT_MAGNITUDE = 1000


def history_file_path():
    """Return a per-user location for persisted calculator history."""
    return user_data_directory() / "history.json"


def load_history(path):
    """Read and validate the saved list of expression/result pairs."""
    if not path.exists():
        return []

    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("History file must contain a list.")

    entries = []
    for item in data:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("expression"), str)
            or not isinstance(item.get("result"), str)
        ):
            raise ValueError("History file contains an invalid entry.")
        entries.append((item["expression"], item["result"]))
    return entries[-HISTORY_LIMIT:]


def save_history(path, entries):
    """Atomically save the most recent calculations."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = [
        {"expression": expression, "result": result}
        for expression, result in entries[-HISTORY_LIMIT:]
    ]
    temporary_path = path.with_name(path.name + ".tmp")
    temporary_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    os.replace(temporary_path, path)


def export_history_to_csv(path, entries):
    """Write calculation history to a CSV file in chronological order."""
    with Path(path).open("w", encoding="utf-8", newline="") as history_file:
        writer = csv.writer(history_file)
        writer.writerow(("Expression", "Result"))
        writer.writerows(entries)


def _apply_percent_operators(expression):
    """Convert postfix percent markers into multiplication by one hundredth."""
    while "%" in expression:
        percent_index = expression.rfind("%")
        end = percent_index - 1
        while end >= 0 and expression[end].isspace():
            end -= 1
        if end < 0:
            raise ValueError("Percent must follow a value.")

        if expression[end] == ")":
            depth = 0
            start = end
            while start >= 0:
                if expression[start] == ")":
                    depth += 1
                elif expression[start] == "(":
                    depth -= 1
                    if depth == 0:
                        break
                start -= 1
            if start < 0:
                raise ValueError("Percent follows an unmatched parenthesis.")
            name_end = start - 1
            while name_end >= 0 and expression[name_end].isspace():
                name_end -= 1
            name_start = name_end
            while name_start >= 0 and (expression[name_start].isalnum() or expression[name_start] == "_"):
                name_start -= 1
            if name_start < name_end:
                start = name_start + 1
        elif expression[end].isdigit() or expression[end] == ".":
            start = end
            while start >= 0 and (expression[start].isdigit() or expression[start] == "."):
                start -= 1
            start += 1
        elif expression[end].isalpha() or expression[end] == "_":
            start = end
            while start >= 0 and (expression[start].isalnum() or expression[start] == "_"):
                start -= 1
            start += 1
        else:
            raise ValueError("Percent must follow a value.")

        operand = expression[start:percent_index].strip()
        expression = f"{expression[:start]}({operand}*0.01){expression[percent_index + 1:]}"
    return expression


class SafeMathEvaluator:
    """Safely evaluates mathematical expressions using Python's AST module."""
    ALLOWED_NODES = (
        ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant,
        ast.Call, ast.Name, ast.Load,
        ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod,
        ast.UAdd, ast.USub
    )
    ALLOWED_NAMES = {"pi", "e"}
    ALLOWED_FUNCS = {
        "sin", "cos", "tan", "asin", "acos", "atan",
        "sqrt", "ln", "log", "factorial"
    }

    @classmethod
    def is_safe(cls, node, depth=0):
        """Validate node types, function calls, and expression nesting."""
        if depth > MAX_EXPRESSION_DEPTH or not isinstance(node, cls.ALLOWED_NODES):
            return False
        if isinstance(node, ast.Name):
            if node.id not in cls.ALLOWED_NAMES and node.id not in cls.ALLOWED_FUNCS:
                return False
        elif isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in cls.ALLOWED_FUNCS:
                return False
            if len(node.args) != 1 or node.keywords:
                return False
        return all(
            cls.is_safe(child, depth + 1)
            for child in ast.iter_child_nodes(node)
        )

    @classmethod
    def evaluate(cls, node, functions, constants):
        """Evaluate a validated AST without Python eval and enforce numeric limits."""
        if isinstance(node, ast.Expression):
            return cls.evaluate(node.body, functions, constants)

        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
                raise ValueError("Only numeric constants are supported.")
            return cls._bounded(float(node.value))

        if isinstance(node, ast.Name):
            if node.id in constants:
                return constants[node.id]
            raise ValueError("Unknown calculator constant.")

        if isinstance(node, ast.UnaryOp):
            operand = cls.evaluate(node.operand, functions, constants)
            if isinstance(node.op, ast.UAdd):
                return operand
            if isinstance(node.op, ast.USub):
                return cls._bounded(-operand)
            raise ValueError("Unsupported unary operator.")

        if isinstance(node, ast.BinOp):
            left = cls.evaluate(node.left, functions, constants)
            right = cls.evaluate(node.right, functions, constants)
            if isinstance(node.op, ast.Add):
                result = left + right
            elif isinstance(node.op, ast.Sub):
                result = left - right
            elif isinstance(node.op, ast.Mult):
                result = left * right
            elif isinstance(node.op, ast.Div):
                result = left / right
            elif isinstance(node.op, ast.Mod):
                result = left % right
            elif isinstance(node.op, ast.Pow):
                if abs(right) > MAX_EXPONENT_MAGNITUDE:
                    raise OverflowError("Exponent is too large.")
                result = left ** right
            else:
                raise ValueError("Unsupported binary operator.")
            return cls._bounded(result)

        if isinstance(node, ast.Call):
            function = functions[node.func.id]
            argument = cls.evaluate(node.args[0], functions, constants)
            return cls._bounded(function(argument))

        raise ValueError("Unsupported expression.")

    @staticmethod
    def _bounded(value):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("Expression did not produce a number.")
        value = float(value)
        if not math.isfinite(value) or abs(value) > MAX_RESULT_MAGNITUDE:
            raise OverflowError("Result is outside the supported range.")
        return value


class ModernCalculator(ctk.CTk):
    def __init__(self):
        super().__init__()

        # Window configuration
        self.title("Modern Calculator")
        self.normal_width = 380
        self.sci_width = 700
        self.window_height = 620
        self.geometry(f"{self.normal_width}x{self.window_height}")
        self.minsize(340, 540)
        self.resizable(True, True)

        # State variables
        self.current_expression = ""
        self.result_displayed = False
        self.sci_mode = False
        self.angle_mode = "DEG"  # "DEG" or "RAD"
        self.memory_value = 0
        self.calculation_history = []
        self.history_path = history_file_path()
        self.app_settings_path = settings_file_path()
        try:
            self.app_settings = load_app_settings(self.app_settings_path)
        except (OSError, ValueError):
            logging.exception("Could not load calculator settings from %s", self.app_settings_path)
            self.app_settings = AppSettings()
            self.after_idle(
                lambda: messagebox.showwarning(
                    "Settings unavailable",
                    "ot be read. You can configure them again.",
                    parent=self,
                )
            )
        self.history_window = None
        self.ai_window = None
        self.theme_mode = "dark"
        self._theme_widgets = []
        self._last_display_text = "0"
        self._last_display_font_size = None

        # Build UI components
        self._register_theme_widget(
            self,
            {"fg_color": "#1B1D24"},
            {"fg_color": "#E9EDF5"}
        )
        self.create_top_bar()
        self.create_display()
        self.create_main_container()
        self.bind_keyboard()
        self._load_history()

    def create_top_bar(self):
        """Top bar contains PII hence should be double checked before making any changes by the review committee bar containing Scientific Mode switch and DEG/RAD toggle."""
        top_frame = ctk.CTkFrame(self, fg_color="transparent")Saved AI and account settings could n
        top_frame.pack(fill="x", padx=18, pady=(16, 0))

        self.sci_toggle_btn = ctk.CTkButton(
            top_frame,
            text="Scientific: OFF",
            font=("Segoe UI Semibold", 12),
            fg_color="#242429",
            hover_color="#323238",
            text_color="#E5E5EA",
            corner_radius=12,
            height=28,
            width=102,
            command=self.toggle_scientific_mode
        )
        self._register_theme_widget(
            self.sci_toggle_btn,
            {"fg_color": "#242429", "hover_color": "#323238", "text_color": "#E5E5EA"},
            {"fg_color": "#DDE3EE", "hover_color": "#CDD6E5", "text_color": "#30384A"}
        )
        self.sci_toggle_btn.pack(side="left")

        self.theme_btn = ctk.CTkButton(
            top_frame,
            text="Theme: Dark",
            font=("Segoe UI Semibold", 12),
            fg_color="#242429",
            hover_color="#323238",
            text_color="#E5E5EA",
            corner_radius=12,
            height=28,
            width=82,
            command=self.toggle_theme
        )
        self._register_theme_widget(
            self.theme_btn,
            {"fg_color": "#242429", "hover_color": "#323238", "text_color": "#E5E5EA"},
            {"fg_color": "#DDE3EE", "hover_color": "#CDD6E5", "text_color": "#30384A"}
        )
        self.theme_btn.pack(side="left", padx=(6, 0))

        self.ai_btn = ctk.CTkButton(
            top_frame,
            text="AI",
            font=("Segoe UI Semibold", 12),
            fg_color="#242429",
            hover_color="#323238",
            text_color="#E5E5EA",
            corner_radius=12,
            height=28,
            width=48,
            command=self.show_ai_assistant,
        )
        self._register_theme_widget(
            self.ai_btn,
            {"fg_color": "#242429", "hover_color": "#323238", "text_color": "#E5E5EA"},
            {"fg_color": "#DDE3EE", "hover_color": "#CDD6E5", "text_color": "#30384A"},
        )
        self.ai_btn.pack(side="right", padx=(0, 6))

        self.history_btn = ctk.CTkButton(
            top_frame,
            text="History",
            font=("Segoe UI Semibold", 12),
            fg_color="#242429",
            hover_color="#323238",
            text_color="#E5E5EA",
            corner_radius=12,
            height=28,
            width=64,
            command=self.show_history
        )
        self._register_theme_widget(
            self.history_btn,
            {"fg_color": "#242429", "hover_color": "#323238", "text_color": "#E5E5EA"},
            {"fg_color": "#DDE3EE", "hover_color": "#CDD6E5", "text_color": "#30384A"}
        )
        self.history_btn.pack(side="right")

        self.angle_btn = ctk.CTkButton(
            top_frame,
            text="DEG",
            font=("Segoe UI Semibold", 12),
            fg_color="#2C2C32",
            hover_color="#3A3A40",
            text_color="#0A84FF",
            corner_radius=12,
            height=28,
            width=54,
            command=self.toggle_angle_mode
        )
        self._register_theme_widget(
            self.angle_btn,
            {"fg_color": "#2C2C32", "hover_color": "#3A3A40", "text_color": "#0A84FF"},
            {"fg_color": "#D6E4F8", "hover_color": "#C7D9F2", "text_color": "#075DB5"}
        )

    def _register_theme_widget(self, widget, dark_options, light_options):
        """Track a widget's colors so the appearance toggle can update it."""
        self._theme_widgets.append((widget, dark_options, light_options))
        options = dark_options if self.theme_mode == "dark" else light_options
        widget.configure(**options)

    def toggle_theme(self):
        """Switch the calculator between its dark and light color palettes."""
        self.theme_mode = "light" if self.theme_mode == "dark" else "dark"
        ctk.set_appearance_mode(self.theme_mode)

        live_widgets = []
        for widget, dark_options, light_options in self._theme_widgets:
            if widget.winfo_exists():
                options = dark_options if self.theme_mode == "dark" else light_options
                widget.configure(**options)
                live_widgets.append((widget, dark_options, light_options))
        self._theme_widgets = live_widgets
        if self.sci_mode:
            self.sci_toggle_btn.configure(
                fg_color="#0A84FF",
                hover_color="#3399FF",
                text_color="#FFFFFF"
            )
        self.theme_btn.configure(text=f"Theme: {self.theme_mode.title()}")

    def create_display(self):
        """Top display area for history expression and current readout."""
        display_frame = ctk.CTkFrame(
            self,
            fg_color="#22252E",
            corner_radius=22,
            border_width=1,
            border_color="#343843"
        )
        self._register_theme_widget(
            display_frame,
            {"fg_color": "#22252E", "border_color": "#343843"},
            {"fg_color": "#E2E8F2", "border_color": "#C5CFDF"}
        )
        display_frame.pack(fill="x", padx=18, pady=(18, 14), ipady=8)

        header = ctk.CTkFrame(display_frame, fg_color="transparent")
        self._register_theme_widget(
            header,
            {"fg_color": "transparent"},
            {"fg_color": "transparent"}
        )
        header.pack(fill="x", padx=16, pady=(4, 0))
        title_label = ctk.CTkLabel(
            header,
            text="CALCULATOR",
            font=("Segoe UI Semibold", 11),
            text_color="#9299A8",
            anchor="w"
        )
        self._register_theme_widget(
            title_label,
            {"text_color": "#9299A8"},
            {"text_color": "#5D6778"}
        )
        title_label.pack(side="left")
        self.memory_indicator = ctk.CTkLabel(
            header,
            text="",
            font=("Segoe UI Semibold", 11),
            text_color="#64D2FF",
            anchor="e"
        )
        self._register_theme_widget(
            self.memory_indicator,
            {"text_color": "#64D2FF"},
            {"text_color": "#0867A8"}
        )
        self.memory_indicator.pack(side="right")

        self.history_label = ctk.CTkLabel(
            display_frame,
            text="",
            font=("Segoe UI", 14),
            text_color="#9BA2B0",
            anchor="e"
        )
        self._register_theme_widget(
            self.history_label,
            {"text_color": "#9BA2B0"},
            {"text_color": "#687386"}
        )
        self.history_label.pack(fill="x", padx=16, pady=(8, 0))

        self.display_label = ctk.CTkLabel(
            display_frame,
            text="0",
            font=("Segoe UI Semibold", 48),
            text_color="#FFFFFF",
            anchor="e"
        )
        self.display_label.pack(fill="x", padx=16, pady=(0, 5))
        self.display_label.bind("<Configure>", self._fit_display_font)

    def _fit_display_font(self, event=None):
        """Scale the readout font to the available width as the window is resized."""
        width = event.width if event is not None else self.display_label.winfo_width()
        if width <= 1:
            return
        char_count = max(len(self._last_display_text), 1)
        font_size = min(48, max(14, int(width / (char_count * 0.62))))
        if font_size != self._last_display_font_size:
            self._last_display_font_size = font_size
            self.display_label.configure(font=("Segoe UI Semibold", font_size))

    def _load_history(self):
        """Restore recent calculations and report unreadable saved history."""
        try:
            self.calculation_history = load_history(self.history_path)
        except (OSError, ValueError):
            logging.exception("Could not load calculator history from %s", self.history_path)
            self.after_idle(
                lambda: messagebox.showwarning(
                    "History unavailable",
                    "Saved calculation history could not be read. New calculations will still work.",
                    parent=self
                )
            )

    def _persist_history(self):
        """Save recent calculations, surfacing file-system errors to the user."""
        try:
            save_history(self.history_path, self.calculation_history)
        except OSError:
            logging.exception("Could not save calculator history to %s", self.history_path)
            messagebox.showerror(
                "Could not save history",
                "The calculation worked, but its history could not be saved.",
                parent=self
            )

    def create_neumorphic_button(
        self,
        parent,
        text,
        command,
        fg_color,
        hover_color,
        text_color="#FFFFFF",
        font_size=20,
        border_color="#454A56",
        corner_radius=17
    ):
        """Create a raised button with a soft lower-right shadow and beveled edge."""
        surface = ctk.CTkFrame(
            parent,
            fg_color="#111319",
            corner_radius=corner_radius
        )
        self._register_theme_widget(
            surface,
            {"fg_color": "#111319"},
            {"fg_color": "#C9D1DF"}
        )
        button = ctk.CTkButton(
            surface,
            text=text,
            font=("Segoe UI Semibold", font_size),
            fg_color=fg_color,
            hover_color=hover_color,
            text_color=text_color,
            border_width=1,
            border_color=border_color,
            corner_radius=max(corner_radius - 2, 1),
            command=command
        )
        self._register_theme_widget(
            button,
            {
                "fg_color": fg_color,
                "hover_color": hover_color,
                "text_color": text_color,
                "border_color": border_color
            },
            {
                "fg_color": {
                    "#242429": "#F0F3F8",
                    "#1C1C21": "#F0F3F8",
                    "#3A3A40": "#DDE3EE",
                }.get(fg_color, fg_color),
                "hover_color": {
                    "#323238": "#E2E8F2",
                    "#2C2C34": "#E2E8F2",
                    "#4C4C54": "#CDD6E5",
                }.get(hover_color, hover_color),
                "text_color": (
                    "#176E9C" if text_color != "#FFFFFF"
                    else "#364155" if fg_color in ("#242429", "#1C1C21", "#3A3A40")
                    else text_color
                ),
                "border_color": "#C3CCDA"
            }
        )
        button.place(relx=0, rely=0, relwidth=0.96, relheight=0.94)
        return surface

    def create_main_container(self):
        """Container holding the scientific keypad (collapsible) and standard keypad."""
        self.body_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.body_frame.pack(fill="both", expand=True, padx=16, pady=(0, 18))

        # Scientific keypad (left side, shown when sci_mode is ON)
        self.sci_frame = ctk.CTkFrame(self.body_frame, fg_color="transparent")
        self.build_scientific_buttons()

        # Standard keypad (right side, always visible)
        self.std_frame = ctk.CTkFrame(self.body_frame, fg_color="transparent")
        self.std_frame.pack(side="right", fill="both", expand=True)
        self.build_standard_buttons()

    def build_scientific_buttons(self):
        """Build grid of scientific operation buttons."""
        for i in range(3):
            self.sci_frame.grid_columnconfigure(i, weight=1, uniform="scicol")
        for i in range(6):
            self.sci_frame.grid_rowconfigure(i, weight=1, uniform="scirow")

        SCI_BG = "#1C1C21"
        SCI_HOVER = "#2C2C34"

        sci_buttons = [
            ("sin", 0, 0), ("cos", 0, 1), ("tan", 0, 2),
            ("asin", 1, 0), ("acos", 1, 1), ("atan", 1, 2),
            ("√", 2, 0), ("xʸ", 2, 1), ("x²", 2, 2),
            ("ln", 3, 0), ("log", 3, 1), ("n!", 3, 2),
            ("(", 4, 0), (")", 4, 1), ("π", 4, 2),
            ("e", 5, 0),
        ]

        for text, row, col in sci_buttons:
            btn = self.create_neumorphic_button(
                self.sci_frame,
                text=text,
                command=lambda t=text: self.on_button_click(t),
                fg_color=SCI_BG,
                hover_color=SCI_HOVER,
                text_color="#8DDEFF",
                font_size=15,
                border_color="#39414B",
                corner_radius=16
            )
            btn.grid(row=row, column=col, padx=4, pady=5, sticky="nsew")

    def build_standard_buttons(self):
        """Build grid of standard numeric and operation buttons."""
        for i in range(4):
            self.std_frame.grid_columnconfigure(i, weight=1, uniform="col")
        for i in range(6):
            self.std_frame.grid_rowconfigure(i, weight=1, uniform="row")

        NUM_BG = "#242429"
        NUM_HOVER = "#323238"
        TOP_BG = "#3A3A40"
        TOP_HOVER = "#4C4C54"
        OP_BG = "#FF9F0A"
        OP_HOVER = "#FFB340"
        EQ_BG = "#0A84FF"
        EQ_HOVER = "#3399FF"

        memory_buttons = [
            ("M+", 0, 0), ("M−", 0, 1), ("MR", 0, 2), ("MC", 0, 3),
        ]
        for text, row, col in memory_buttons:
            btn = self.create_neumorphic_button(
                self.std_frame,
                text=text,
                command=lambda t=text: self.on_button_click(t),
                fg_color="#1C1C21",
                hover_color="#2C2C34",
                text_color="#64D2FF",
                font_size=13,
                border_color="#38404B",
                corner_radius=12
            )
            btn.grid(row=row, column=col, padx=4, pady=4, sticky="nsew")

        buttons = [
            ("C", 1, 0, TOP_BG, TOP_HOVER, 1),
            ("⌫", 1, 1, TOP_BG, TOP_HOVER, 1),
            ("%", 1, 2, TOP_BG, TOP_HOVER, 1),
            ("÷", 1, 3, OP_BG,  OP_HOVER,  1),

            ("7", 2, 0, NUM_BG, NUM_HOVER, 1),
            ("8", 2, 1, NUM_BG, NUM_HOVER, 1),
            ("9", 2, 2, NUM_BG, NUM_HOVER, 1),
            ("×", 2, 3, OP_BG,  OP_HOVER,  1),

            ("4", 3, 0, NUM_BG, NUM_HOVER, 1),
            ("5", 3, 1, NUM_BG, NUM_HOVER, 1),
            ("6", 3, 2, NUM_BG, NUM_HOVER, 1),
            ("−", 3, 3, OP_BG,  OP_HOVER,  1),

            ("1", 4, 0, NUM_BG, NUM_HOVER, 1),
            ("2", 4, 1, NUM_BG, NUM_HOVER, 1),
            ("3", 4, 2, NUM_BG, NUM_HOVER, 1),
            ("+", 4, 3, OP_BG,  OP_HOVER, 1),

            ("0", 5, 0, NUM_BG, NUM_HOVER, 2),
            (".", 5, 2, NUM_BG, NUM_HOVER, 1),
            ("=", 5, 3, EQ_BG,  EQ_HOVER, 1),
        ]

        for text, row, col, bg, hover, span in buttons:
            border_color = "#FFD18A" if bg == OP_BG else (
                "#8CC8FF" if bg == EQ_BG else "#454A56"
            )
            btn = self.create_neumorphic_button(
                self.std_frame,
                text=text,
                command=lambda t=text: self.on_button_click(t),
                fg_color=bg,
                hover_color=hover,
                text_color="#FFFFFF",
                font_size=22,
                border_color=border_color,
                corner_radius=18
            )
            btn.grid(row=row, column=col, columnspan=span, padx=5, pady=5, sticky="nsew")

    def toggle_scientific_mode(self):
        """Toggle scientific keypad and adjust window dimensions."""
        self.sci_mode = not self.sci_mode
        if self.sci_mode:
            self.sci_toggle_btn.configure(
                text="Scientific: ON",
                fg_color="#0A84FF",
                hover_color="#3399FF",
                text_color="#FFFFFF"
            )
            self.angle_btn.pack(side="right")
            self.sci_frame.pack(side="left", fill="both", expand=True, padx=(0, 8), before=self.std_frame)
            self.geometry(f"{self.sci_width}x{max(self.winfo_height(), 540)}")
        else:
            if self.theme_mode == "dark":
                inactive_colors = {
                    "fg_color": "#242429",
                    "hover_color": "#323238",
                    "text_color": "#E5E5EA"
                }
            else:
                inactive_colors = {
                    "fg_color": "#DDE3EE",
                    "hover_color": "#CDD6E5",
                    "text_color": "#30384A"
                }
            self.sci_toggle_btn.configure(
                text="Scientific: OFF",
                **inactive_colors
            )
            self.angle_btn.pack_forget()
            self.sci_frame.pack_forget()
            self.geometry(f"{self.normal_width}x{max(self.winfo_height(), 540)}")

    def toggle_angle_mode(self):
        """Switch trigonometric calculation between Degrees and Radians."""
        self.angle_mode = "RAD" if self.angle_mode == "DEG" else "DEG"
        self.angle_btn.configure(text=self.angle_mode)

    def show_ai_assistant(self):
        """Open the AI math and local Google account window."""
        if self.ai_window is not None and self.ai_window.winfo_exists():
            self.ai_window.focus()
            return
        self.ai_window = AssistantWindow(self)

    def bind_keyboard(self):
        """Bind physical keyboard keys to calculator inputs."""
        self.bind("<Key>", self.on_key_press)
        self.bind("<Return>", lambda _event: self._handle_key("="))
        self.bind("<KP_Enter>", lambda _event: self._handle_key("="))
        self.bind("<BackSpace>", lambda _event: self._handle_key("⌫"))
        self.bind("<Escape>", lambda _event: self._handle_key("C"))

    def _handle_key(self, value):
        self.on_button_click(value)
        return "break"

    def on_key_press(self, event):
        shortcut = event.char.lower()
        if shortcut == "h":
            self.show_history()
            return "break"
        if shortcut == "s":
            self.toggle_scientific_mode()
            return "break"
        if shortcut == "t":
            self.toggle_theme()
            return "break"
        if shortcut == "a":
            self.show_ai_assistant()
            return "break"

        char_map = {
            "/": "÷",
            "*": "×",
            "-": "−",
            "+": "+",
            "%": "%",
            ".": ".",
            "^": "^",
            "(": "(",
            ")": ")",
        }
        if event.char.isdigit():
            self.on_button_click(event.char)
            return "break"
        elif event.char in char_map:
            self.on_button_click(char_map[event.char])
            return "break"

    def on_button_click(self, value):
        """Main input router for all button clicks and keypresses."""
        if value in ("M+", "M−"):
            self.adjust_memory(1 if value == "M+" else -1)
            return

        if value == "MR":
            self.recall_memory()
            return

        if value == "MC":
            self.memory_value = 0
            self.memory_indicator.configure(text="")
            return

        if value == "C":
            self.current_expression = ""
            self.history_label.configure(text="")
            self.update_display("0")
            self.result_displayed = False
            return

        if value == "⌫":
            if self.result_displayed:
                self.current_expression = ""
                self.result_displayed = False
            else:
                for func in ("sin(", "cos(", "tan(", "√("):
                    if self.current_expression.endswith(func):
                        self.current_expression = self.current_expression[:-len(func)]
                        break
                else:
                    self.current_expression = self.current_expression[:-1]

            self.update_display(self.current_expression or "0")
            return

        if value == "=":
            self.evaluate_expression()
            return

        if value == "n!":
            self.apply_factorial()
            return

        insert_map = {
            "sin": "sin(",
            "cos": "cos(",
            "tan": "tan(",
            "asin": "asin(",
            "acos": "acos(",
            "atan": "atan(",
            "ln": "ln(",
            "log": "log(",
            "√": "√(",
            "xʸ": "^",
            "x²": "^2"
        }
        to_insert = insert_map.get(value, value)

        operators = ("÷", "×", "−", "+", "^")

        if self.result_displayed:
            if to_insert in operators or to_insert == "^2" or to_insert == "%":
                self.result_displayed = False
            else:
                self.current_expression = ""
                self.result_displayed = False

        if to_insert in operators:
            if not self.current_expression:
                if to_insert == "−":
                    self.current_expression = "−"
                    self.update_display(self.current_expression)
                return

            if self.current_expression[-1] in operators:
                if to_insert == "−" and self.current_expression[-1] in ("×", "÷"):
                    self.current_expression += to_insert
                    self.update_display(self.current_expression)
                    return
                self.current_expression = self.current_expression[:-1] + to_insert
                self.update_display(self.current_expression)
                return

        if to_insert == ".":
            tokens = re.split(r"[+\-−×÷%^()]", self.current_expression)
            last_token = tokens[-1] if tokens else ""
            if "." in last_token:
                return
            if not last_token:
                to_insert = "0."

        if to_insert.isdigit() and to_insert != "0" and self.current_expression.endswith("0"):
            tokens = re.split(r"[+\-−×÷%^()]", self.current_expression)
            if tokens and tokens[-1] == "0":
                self.current_expression = self.current_expression[:-1]

        self.current_expression += to_insert
        self.update_display(self.current_expression)

    def apply_factorial(self):
        """Wrap the trailing integer literal in a factorial call."""
        match = re.search(r"(?:\d+(?:\.\d*)?|\.\d+)$", self.current_expression)
        if match is None:
            return
        self.current_expression = (
            self.current_expression[:match.start()]
            + f"factorial({match.group()})"
        )
        self.result_displayed = False
        self.update_display(self.current_expression)

    def _trig_func(self, fn, name):
        """Wraps trigonometric functions to respect DEG/RAD mode and catch singularities."""
        def wrapped(x):
            if name == "tan":
                if self.angle_mode == "DEG":
                    if abs((x - 90) % 180) < 1e-9 or abs((x + 90) % 180) < 1e-9:
                        raise ValueError("Tangent undefined at 90°")
                    return math.tan(math.radians(x))
                else:
                    half_pi = math.pi / 2
                    if abs((x - half_pi) % math.pi) < 1e-9 or abs((x + half_pi) % math.pi) < 1e-9:
                        raise ValueError("Tangent undefined at π/2")
                    return math.tan(x)

            if name in ("asin", "acos", "atan"):
                result = fn(x)
                return math.degrees(result) if self.angle_mode == "DEG" else result

            if self.angle_mode == "DEG":
                return fn(math.radians(x))
            return fn(x)
        return wrapped

    @staticmethod
    def _factorial(value):
        """Calculate factorial for a non-negative integer within display limits."""
        if value < 0 or not value.is_integer():
            raise ValueError("Factorial requires a non-negative integer.")
        if value > 69:
            raise OverflowError("Factorial is too large to display.")
        return math.factorial(int(value))

    def _format_result(self, result):
        """Formats numeric results cleanly without trailing decimals or floating point noise."""
        if isinstance(result, bool) or not isinstance(result, (int, float)):
            raise ValueError("Invalid result")

        if not math.isfinite(result):
            raise OverflowError("Result is non-finite")

        if isinstance(result, float):
            result = round(result, 10)
            if result.is_integer():
                return str(int(result))
            formatted = f"{result:.10g}"
            if formatted == "-0":
                formatted = "0"
            return formatted

        return str(result)

    def _show_error(self, expression, message="Error"):
        """Displays an error state while keeping context in history."""
        self.history_label.configure(text=f"{expression} =")
        self.update_display(message)
        self.current_expression = ""
        self.result_displayed = True

    @staticmethod
    def _friendly_error_message(error):
        """Translate calculation exceptions into concise calculator messages."""
        if isinstance(error, ZeroDivisionError):
            return "Cannot divide by zero"
        if isinstance(error, OverflowError):
            return "Number is too large"
        if isinstance(error, SyntaxError):
            return "Invalid expression"
        if isinstance(error, NameError):
            return "Unknown function or constant"
        if isinstance(error, ValueError) and str(error) == "math domain error":
            return "Function input is out of range"
        if isinstance(error, ValueError) and str(error):
            return str(error)
        return "Invalid expression"

    def _evaluate_expression_value(self, display_expr):
        """Evaluate a display expression after validating its allowed AST nodes."""
        if len(display_expr) > MAX_EXPRESSION_LENGTH:
            raise ValueError("Expression is too long.")

        nesting_depth = 0
        for character in display_expr:
            if character == "(":
                nesting_depth += 1
                if nesting_depth > MAX_EXPRESSION_DEPTH:
                    raise ValueError("Expression nesting is too deep.")
            elif character == ")":
                nesting_depth -= 1
                if nesting_depth < 0:
                    raise ValueError("Expression has unmatched closing parentheses.")

        open_parens = display_expr.count("(")
        close_parens = display_expr.count(")")
        if open_parens > close_parens:
            display_expr += ")" * (open_parens - close_parens)

        expr = (
            display_expr.replace("×", "*")
            .replace("÷", "/")
            .replace("−", "-")
            .replace("^", "**")
            .replace("√(", "sqrt(")
            .replace("π", "pi")
        )
        expr = _apply_percent_operators(expr)
        number_token = r"(?<![\d.])(?:\d+(?:\.\d*)?|\.\d+)(?![\d.])"
        constant_token = r"(?<![A-Za-z_])(?:pi|e)(?![A-Za-z_])"
        operand_end = rf"(?:{number_token}|{constant_token}|\))"
        operand_start = rf"(?:{number_token}|{constant_token}|\(|[A-Za-z_]\w*\s*\()"
        expr = re.sub(rf"({operand_end})(?={operand_start})", r"\1*", expr)

        parsed = ast.parse(expr, mode="eval")
        if not SafeMathEvaluator.is_safe(parsed):
            raise ValueError("Invalid expression")

        safe_env = {
            "sin": self._trig_func(math.sin, "sin"),
            "cos": self._trig_func(math.cos, "cos"),
            "tan": self._trig_func(math.tan, "tan"),
            "asin": self._trig_func(math.asin, "asin"),
            "acos": self._trig_func(math.acos, "acos"),
            "atan": self._trig_func(math.atan, "atan"),
            "sqrt": math.sqrt,
            "ln": math.log,
            "log": math.log10,
            "factorial": self._factorial,
        }
        constants = {
            "pi": math.pi,
            "e": math.e,
        }
        return SafeMathEvaluator.evaluate(parsed, safe_env, constants)

    def adjust_memory(self, direction):
        """Add or subtract the current expression from calculator memory."""
        if not self.current_expression:
            return
        try:
            value = self._evaluate_expression_value(self.current_expression)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError("Memory only supports numeric values")
            if not math.isfinite(value):
                raise OverflowError("Result is non-finite")
            self.memory_value += direction * value
            self.memory_indicator.configure(text="M")
        except (
            ZeroDivisionError, OverflowError, SyntaxError,
            TypeError, ValueError, NameError
        ) as error:
            self._show_error(self.current_expression, self._friendly_error_message(error))

    def recall_memory(self):
        """Insert the stored memory value into the current expression."""
        value = self._format_result(self.memory_value)
        self.memory_indicator.configure(text="M")
        if self.result_displayed or not self.current_expression:
            self.current_expression = value
        else:
            self.current_expression += value
        self.result_displayed = False
        self.update_display(self.current_expression)

    def show_history(self):
        """Open a window containing recent calculations that can be recalled."""
        if self.history_window is not None and self.history_window.winfo_exists():
            self.history_window.focus()
            return

        self.history_window = ctk.CTkToplevel(self)
        self.history_window.title("Calculation History")
        self.history_window.geometry("360x420")
        self.history_window.configure(fg_color="#121214")
        self._register_theme_widget(
            self.history_window,
            {"fg_color": "#121214"},
            {"fg_color": "#E9EDF5"}
        )

        header = ctk.CTkFrame(self.history_window, fg_color="transparent")
        self._register_theme_widget(
            header,
            {"fg_color": "transparent"},
            {"fg_color": "transparent"}
        )
        header.pack(fill="x", padx=14, pady=(14, 8))
        title = ctk.CTkLabel(
            header,
            text="Recent calculations",
            font=("Segoe UI Semibold", 16),
            text_color="#FFFFFF"
        )
        self._register_theme_widget(
            title,
            {"text_color": "#FFFFFF"},
            {"text_color": "#283246"}
        )
        title.pack(side="left")
        clear_button = ctk.CTkButton(
            header,
            text="Clear",
            width=62,
            height=28,
            fg_color="#3A3A40",
            hover_color="#4C4C54",
            command=self.clear_history
        )
        self._register_theme_widget(
            clear_button,
            {"fg_color": "#3A3A40", "hover_color": "#4C4C54", "text_color": "#FFFFFF"},
            {"fg_color": "#DDE3EE", "hover_color": "#CDD6E5", "text_color": "#30384A"}
        )
        clear_button.pack(side="right")

        export_button = ctk.CTkButton(
            header,
            text="Export CSV",
            width=78,
            height=28,
            fg_color="#3A3A40",
            hover_color="#4C4C54",
            command=self.export_history
        )
        self._register_theme_widget(
            export_button,
            {"fg_color": "#3A3A40", "hover_color": "#4C4C54", "text_color": "#FFFFFF"},
            {"fg_color": "#DDE3EE", "hover_color": "#CDD6E5", "text_color": "#30384A"}
        )
        export_button.pack(side="right", padx=(0, 8))

        self.history_items_frame = ctk.CTkScrollableFrame(
            self.history_window,
            fg_color="transparent"
        )
        self._register_theme_widget(
            self.history_items_frame,
            {"fg_color": "transparent"},
            {"fg_color": "transparent"}
        )
        self.history_items_frame.pack(fill="both", expand=True, padx=10, pady=(0, 12))
        self.refresh_history_window()

    def refresh_history_window(self):
        """Refresh the history list after a calculation or clear action."""
        for child in self.history_items_frame.winfo_children():
            child.destroy()
        self._theme_widgets = [
            item for item in self._theme_widgets if item[0].winfo_exists()
        ]

        if not self.calculation_history:
            empty_label = ctk.CTkLabel(
                self.history_items_frame,
                text="No calculations yet",
                text_color="#8E8E93"
            )
            self._register_theme_widget(
                empty_label,
                {"text_color": "#8E8E93"},
                {"text_color": "#687386"}
            )
            empty_label.pack(pady=16)
            return

        for expression, result in reversed(self.calculation_history):
            entry = ctk.CTkButton(
                self.history_items_frame,
                text=f"{expression} = {result}",
                anchor="e",
                fg_color="#242429",
                hover_color="#323238",
                command=lambda value=result: self.recall_history_result(value)
            )
            self._register_theme_widget(
                entry,
                {"fg_color": "#242429", "hover_color": "#323238", "text_color": "#FFFFFF"},
                {"fg_color": "#F0F3F8", "hover_color": "#E2E8F2", "text_color": "#364155"}
            )
            entry.pack(fill="x", pady=3)

    def recall_history_result(self, value):
        """Use a selected history result as the current calculator value."""
        self.current_expression = value
        self.result_displayed = True
        self.update_display(value)
        self.focus_force()

    def clear_history(self):
        """Remove saved calculations from the history list."""
        if not self.calculation_history:
            return
        if not messagebox.askyesno(
            "Clear history",
            "Delete all saved calculations? This cannot be undone.",
            parent=self
        ):
            return
        self.calculation_history.clear()
        self._persist_history()
        self.refresh_history_window()

    def export_history(self):
        """Save calculation history as a CSV file selected by the user."""
        if not self.calculation_history:
            messagebox.showinfo(
                "No history",
                "There are no calculations to export.",
                parent=self
            )
            return

        destination = filedialog.asksaveasfilename(
            parent=self,
            title="Export calculation history",
            defaultextension=".csv",
            filetypes=(("CSV files", "*.csv"),),
            initialfile="calculator-history.csv"
        )
        if not destination:
            return

        try:
            export_history_to_csv(destination, self.calculation_history)
        except OSError:
            logging.exception("Could not export calculator history to %s", destination)
            messagebox.showerror(
                "Export failed",
                "Calculation history could not be written to that file.",
                parent=self
            )
            return

        messagebox.showinfo(
            "Export complete",
            f"Exported {len(self.calculation_history)} calculations.",
            parent=self
        )

    def evaluate_expression(self):
        """Parses and safely evaluates the current mathematical expression."""
        if not self.current_expression:
            return

        display_expr = self.current_expression

        try:
            result = self._evaluate_expression_value(display_expr)
            formatted_result = self._format_result(result)

            self.history_label.configure(text=f"{display_expr} =")
            self.current_expression = formatted_result
            self.update_display(self.current_expression)
            self.result_displayed = True
            self.calculation_history.append((display_expr, formatted_result))
            self.calculation_history = self.calculation_history[-HISTORY_LIMIT:]
            self._persist_history()
            if self.history_window is not None and self.history_window.winfo_exists():
                self.refresh_history_window()

        except (
            ZeroDivisionError, OverflowError, SyntaxError,
            TypeError, ValueError, NameError
        ) as error:
            self._show_error(display_expr, self._friendly_error_message(error))

    def update_display(self, text):
        """Updates the main readout label and dynamically scales font size."""
        self._last_display_text = text
        self.display_label.configure(text=text)
        self._fit_display_font()


if __name__ == "__main__":
    app = ModernCalculator()
    app.mainloop()

