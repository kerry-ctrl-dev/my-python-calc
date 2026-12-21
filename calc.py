import ast
import math
import re
import customtkinter as ctk

# --- APPEARANCE & THEME CONFIGURATION ---
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class SafeMathEvaluator:
    """Safely evaluates mathematical expressions using Python's AST module."""
    ALLOWED_NODES = (
        ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant,
        ast.Call, ast.Name, ast.Load,
        ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod,
        ast.UAdd, ast.USub
    )
    ALLOWED_NAMES = {"pi", "e"}
    ALLOWED_FUNCS = {"sin", "cos", "tan", "sqrt"}

    @classmethod
    def is_safe(cls, node):
        """Recursively validates that the AST contains only allowed mathematical operations."""
        if not isinstance(node, cls.ALLOWED_NODES):
            return False
        if isinstance(node, ast.Name):
            if node.id not in cls.ALLOWED_NAMES and node.id not in cls.ALLOWED_FUNCS:
                return False
        elif isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in cls.ALLOWED_FUNCS:
                return False
            if len(node.args) != 1 or node.keywords:
                return False
        return all(cls.is_safe(child) for child in ast.iter_child_nodes(node))


class ModernCalculator(ctk.CTk):
    def __init__(self):
        super().__init__()

        # Window configuration
        self.title("Modern Calculator")
        self.normal_width = 380
        self.sci_width = 570
        self.window_height = 620
        self.geometry(f"{self.normal_width}x{self.window_height}")
        self.resizable(False, False)
        self.configure(fg_color="#1B1D24")

        # State variables
        self.current_expression = ""
        self.result_displayed = False
        self.sci_mode = False
        self.angle_mode = "DEG"  # "DEG" or "RAD"
        self.memory_value = 0
        self.calculation_history = []
        self.history_window = None

        # Build UI components
        self.create_top_bar()
        self.create_display()
        self.create_main_container()
        self.bind_keyboard()

    def create_top_bar(self):
        """Top bar containing Scientific Mode switch and DEG/RAD toggle."""
        top_frame = ctk.CTkFrame(self, fg_color="transparent")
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
            width=115,
            command=self.toggle_scientific_mode
        )
        self.sci_toggle_btn.pack(side="left")

        self.history_btn = ctk.CTkButton(
            top_frame,
            text="History",
            font=("Segoe UI Semibold", 12),
            fg_color="#242429",
            hover_color="#323238",
            text_color="#E5E5EA",
            corner_radius=12,
            height=28,
            width=72,
            command=self.show_history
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

    def create_display(self):
        """Top display area for history expression and current readout."""
        display_frame = ctk.CTkFrame(
            self,
            fg_color="#22252E",
            corner_radius=22,
            border_width=1,
            border_color="#343843"
        )
        display_frame.pack(fill="x", padx=18, pady=(18, 14), ipady=8)

        header = ctk.CTkFrame(display_frame, fg_color="transparent")
        header.pack(fill="x", padx=16, pady=(4, 0))
        ctk.CTkLabel(
            header,
            text="CALCULATOR",
            font=("Segoe UI Semibold", 11),
            text_color="#9299A8",
            anchor="w"
        ).pack(side="left")
        self.memory_indicator = ctk.CTkLabel(
            header,
            text="",
            font=("Segoe UI Semibold", 11),
            text_color="#64D2FF",
            anchor="e"
        )
        self.memory_indicator.pack(side="right")

        self.history_label = ctk.CTkLabel(
            display_frame,
            text="",
            font=("Segoe UI", 14),
            text_color="#9BA2B0",
            anchor="e"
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
        for i in range(2):
            self.sci_frame.grid_columnconfigure(i, weight=1, uniform="scicol")
        for i in range(5):
            self.sci_frame.grid_rowconfigure(i, weight=1, uniform="scirow")

        SCI_BG = "#1C1C21"
        SCI_HOVER = "#2C2C34"

        sci_buttons = [
            ("sin", 0, 0), ("cos", 0, 1),
            ("tan", 1, 0), ("√", 1, 1),
            ("xʸ",  2, 0), ("x²", 2, 1),
            ("(", 3, 0), (")", 3, 1),
            ("π", 4, 0), ("e", 4, 1),
        ]

        for text, row, col in sci_buttons:
            btn = self.create_neumorphic_button(
                self.sci_frame,
                text=text,
                command=lambda t=text: self.on_button_click(t),
                fg_color=SCI_BG,
                hover_color=SCI_HOVER,
                text_color="#8DDEFF",
                font_size=17,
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
            ("÷", 1, 3, OP_BG, OP_HOVER, 1),
            ("7", 2, 0, NUM_BG, NUM_HOVER, 1),
            ("8", 2, 1, NUM_BG, NUM_HOVER, 1),
            ("9", 2, 2, NUM_BG, NUM_HOVER, 1),
            ("×", 2, 3, OP_BG, OP_HOVER, 1),
            ("4", 3, 0, NUM_BG, NUM_HOVER, 1),
            ("5", 3, 1, NUM_BG, NUM_HOVER, 1),
            ("6", 3, 2, NUM_BG, NUM_HOVER, 1),
            ("−", 3, 3, OP_BG, OP_HOVER, 1),
            ("1", 4, 0, NUM_BG, NUM_HOVER, 1),
            ("2", 4, 1, NUM_BG, NUM_HOVER, 1),
            ("3", 4, 2, NUM_BG, NUM_HOVER, 1),
            ("+", 4, 3, OP_BG, OP_HOVER, 1),
            ("0", 5, 0, NUM_BG, NUM_HOVER, 2),
            (".", 5, 2, NUM_BG, NUM_HOVER, 1),
            ("=", 5, 3, EQ_BG, EQ_HOVER, 1),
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
            self.sci_toggle_btn.configure(text="Scientific: ON", fg_color="#0A84FF", text_color="#FFFFFF")
            self.angle_btn.pack(side="right")
            self.sci_frame.pack(side="left", fill="both", expand=True, padx=(0, 8), before=self.std_frame)
            self.geometry(f"{self.sci_width}x{self.window_height}")
        else:
            self.sci_toggle_btn.configure(text="Scientific: OFF", fg_color="#242429", text_color="#E5E5EA")
            self.angle_btn.pack_forget()
            self.sci_frame.pack_forget()
            self.geometry(f"{self.normal_width}x{self.window_height}")

    def toggle_angle_mode(self):
        """Switch trigonometric calculation between Degrees and Radians."""
        self.angle_mode = "RAD" if self.angle_mode == "DEG" else "DEG"
        self.angle_btn.configure(text=self.angle_mode)

    def bind_keyboard(self):
        """Bind physical keyboard keys to calculator inputs."""
        self.bind("<Key>", self.on_key_press)
        self.bind("<Return>", lambda event: self._handle_key("="))
        self.bind("<KP_Enter>", lambda event: self._handle_key("="))
        self.bind("<BackSpace>", lambda event: self._handle_key("⌫"))
        self.bind("<Escape>", lambda event: self._handle_key("C"))

    def _handle_key(self, value):
        self.on_button_click(value)
        return "break"

    def on_key_press(self, event):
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

        insert_map = {
            "sin": "sin(",
            "cos": "cos(",
            "tan": "tan(",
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
            tokens = re.split(r"[+\\-−×÷%^()]", self.current_expression)
            last_token = tokens[-1] if tokens else ""
            if "." in last_token:
                return
            if not last_token:
                to_insert = "0."

        if to_insert.isdigit() and to_insert != "0" and self.current_expression.endswith("0"):
            tokens = re.split(r"[+\\-−×÷%^()]", self.current_expression)
            if tokens and tokens[-1] == "0":
                self.current_expression = self.current_expression[:-1]

        self.current_expression += to_insert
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

            if self.angle_mode == "DEG":
                return fn(math.radians(x))
            return fn(x)
        return wrapped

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

    def _evaluate_expression_value(self, display_expr):
        """Evaluate a display expression after validating its allowed AST nodes."""
        open_parens = display_expr.count("(")
        close_parens = display_expr.count(")")
        if open_parens > close_parens:
            display_expr += ")" * (open_parens - close_parens)

        expr = (
            display_expr.replace("×", "*")
            .replace("÷", "/")
            .replace("−", "-")
            .replace("%", "/100")
            .replace("^", "**")
            .replace("√(", "sqrt(")
            .replace("π", "pi")
        )

        parsed = ast.parse(expr, mode="eval")
        if not SafeMathEvaluator.is_safe(parsed):
            raise ValueError("Invalid expression")

        safe_env = {
            "sin": self._trig_func(math.sin, "sin"),
            "cos": self._trig_func(math.cos, "cos"),
            "tan": self._trig_func(math.tan, "tan"),
            "sqrt": math.sqrt,
            "pi": math.pi,
            "e": math.e,
        }
        compiled = compile(parsed, "<calculator>", "eval")
        return eval(compiled, {"__builtins__": {}}, safe_env)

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
        except ZeroDivisionError:
            self._show_error(self.current_expression, "Can't ÷ 0")
        except OverflowError:
            self._show_error(self.current_expression, "Overflow")
        except (SyntaxError, TypeError, ValueError, NameError):
            self._show_error(self.current_expression, "Error")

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

        header = ctk.CTkFrame(self.history_window, fg_color="transparent")
        header.pack(fill="x", padx=14, pady=(14, 8))
        ctk.CTkLabel(
            header,
            text="Recent calculations",
            font=("Segoe UI Semibold", 16),
            text_color="#FFFFFF"
        ).pack(side="left")
        ctk.CTkButton(
            header,
            text="Clear",
            width=62,
            height=28,
            fg_color="#3A3A40",
            hover_color="#4C4C54",
            command=self.clear_history
        ).pack(side="right")

        self.history_items_frame = ctk.CTkScrollableFrame(
            self.history_window,
            fg_color="transparent"
        )
        self.history_items_frame.pack(fill="both", expand=True, padx=10, pady=(0, 12))
        self.refresh_history_window()

    def refresh_history_window(self):
        """Refresh the history list after a calculation or clear action."""
        for child in self.history_items_frame.winfo_children():
            child.destroy()

        if not self.calculation_history:
            ctk.CTkLabel(
                self.history_items_frame,
                text="No calculations yet",
                text_color="#8E8E93"
            ).pack(pady=16)
            return

        for expression, result in reversed(self.calculation_history):
            ctk.CTkButton(
                self.history_items_frame,
                text=f"{expression} = {result}",
                anchor="e",
                fg_color="#242429",
                hover_color="#323238",
                command=lambda value=result: self.recall_history_result(value)
            ).pack(fill="x", pady=3)

    def recall_history_result(self, value):
        """Use a selected history result as the current calculator value."""
        self.current_expression = value
        self.result_displayed = True
        self.update_display(value)
        self.focus_force()

    def clear_history(self):
        """Remove saved calculations from the history list."""
        self.calculation_history.clear()
        self.refresh_history_window()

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
            self.calculation_history = self.calculation_history[-50:]
            if self.history_window is not None and self.history_window.winfo_exists():
                self.refresh_history_window()

        except ZeroDivisionError:
            self._show_error(display_expr, "Can't ÷ 0")
        except OverflowError:
            self._show_error(display_expr, "Overflow")
        except (SyntaxError, TypeError, ValueError, NameError):
            self._show_error(display_expr, "Error")

    def update_display(self, text):
        """Updates the main readout label and dynamically scales font size."""
        length = len(text)
        if length <= 9:
            font_size = 44
        elif length <= 14:
            font_size = 32
        else:
            font_size = 22
        self.display_label.configure(text=text, font=("Segoe UI Semibold", font_size))


if __name__ == "__main__":
    app = ModernCalculator()
    app.mainloop()
