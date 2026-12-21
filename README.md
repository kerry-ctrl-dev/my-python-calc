# Modern Python Calculator

A desktop calculator built with Python and CustomTkinter. It features a soft neumorphic dark interface, a standard keypad, and an optional scientific keypad.

## Features

- Standard arithmetic, parentheses, decimals, and percentage input
- Scientific mode with `sin`, `cos`, `tan`, square root, powers, π, and e
- Degree/radian selection for trigonometric functions
- Memory operations: **M+**, **M−**, **MR**, and **MC**
- Calculation history with clickable results; the most recent 50 calculations are kept while the app is open
- Raised, softly beveled buttons and a recessed display panel
- Keyboard input, including Enter to calculate, Backspace to delete, and Escape to clear
- Restricted expression parsing for supported math operations

Memory and history are held in memory and reset when the application closes.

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

Use the on-screen buttons to toggle scientific mode, switch between degrees and radians, open history, and operate calculator memory.
