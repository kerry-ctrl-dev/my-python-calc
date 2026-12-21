# Modern Python Calculator

A desktop calculator built with Python and CustomTkinter. It features a soft neumorphic dark interface, a standard keypad, and an optional scientific keypad.

## Features

- Standard arithmetic, parentheses, decimals, and percentage input
- Scientific mode with trigonometric and inverse-trigonometric functions, square root, powers, factorial, `ln`, `log`, π, and e
- Degree/radian selection for trigonometric functions
- Memory operations: **M+**, **M−**, **MR**, and **MC**
- Calculation history with clickable results; the most recent 50 calculations are saved between runs
- Raised, softly beveled buttons and a recessed display panel
- Dark/light theme toggle and a resizable window that adjusts the display to fit
- Keyboard input, including Enter to calculate, Backspace to delete, and Escape to clear
- Bounded expression parsing and numeric limits for supported math operations

Calculation history is stored in the user's application data/state directory. Calculator memory resets when the app closes.

## Requirements

- Python 3.10 or later
- Windows, macOS, or Linux with a graphical desktop environment

Install the Python dependency from the project directory:

```powershell
python -m pip install -r requirements.txt
```

## Run

```powershell
python calc.py
```

On Windows, if you use a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe calc.py
```

## Keyboard controls

| Key | Action |
| --- | --- |
| `0`–`9`, `.`, `+`, `-`, `*`, `/`, `%`, `^`, `(`, `)` | Enter a value or operator |
| `Enter` | Calculate |
| `Backspace` | Delete the last input |
| `Escape` | Clear the current calculation |
| `H` | Open calculation history |
| `S` | Toggle scientific mode |
| `T` | Switch light/dark theme |

Use the on-screen buttons to switch between degrees and radians and operate calculator memory. The app limits expression length, nesting depth, exponent size, and result magnitude to keep calculations responsive.

## Run tests

```powershell
python -m unittest discover -s tests -v
```
