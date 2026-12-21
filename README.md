# Modern Python Calculator

[![Tests](https://github.com/kerry-ctrl-dev/my-python-calc/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/kerry-ctrl-dev/my-python-calc/actions/workflows/ci.yml)

A desktop calculator built with Python and CustomTkinter. It features a soft neumorphic dark interface, a standard keypad, and an optional scientific keypad.

## Features

- Standard arithmetic, parentheses, decimals, and percentage input
- Scientific mode with trigonometric and inverse-trigonometric functions, square root, powers, factorial, `ln`, `log`, π, and e
- Degree/radian selection for trigonometric functions
- Memory operations: **M+**, **M−**, **MR**, and **MC**
- Calculation history with clickable results; the most recent 50 calculations are saved between runs
- Export calculation history to CSV, with a confirmation before clearing saved entries
- Raised, softly beveled buttons and a recessed display panel
- Dark/light theme toggle and a resizable window that adjusts the display to fit
- Keyboard input, including Enter to calculate, Backspace to delete, and Escape to clear
- Implicit multiplication (for example `2(3+4)`, `2π`, and `2sin(30)`)
- Postfix percent conversion (`50%` evaluates to `0.5`; `200+10%` evaluates to `200.1`)
- Readable messages for invalid input, out-of-range functions, and division by zero
- Bounded expression parsing and numeric limits for supported math operations
- An AI math assistant for word problems and advanced questions, supporting OpenAI, Anthropic, Google Gemini, and OpenAI-compatible endpoints
- API keys stored in the operating system credential store, not in the settings file
- Optional Google sign-in using a verified desktop OAuth flow; the profile stays on this computer

Calculation history and non-secret settings are stored in the user's application data/state directory. Calculator memory resets when the app closes. Google sign-in creates a local profile only; this desktop app does not have a cloud account service or sync data between devices.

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
| `A` | Open the AI Math Assistant |

Use the on-screen buttons to switch between degrees and radians and operate calculator memory. The app limits expression length, nesting depth, exponent size, and result magnitude to keep calculations responsive.

Press `A` or select **AI** to open the AI Math Assistant.

## AI math assistant

1. Select **AI Settings**, choose a provider, and enter its model name. The provider account and API access must already be set up with that provider.
2. Enter the API key. It is saved with the operating system's credential manager (Windows Credential Manager, macOS Keychain, or the Linux Secret Service); it is not written to the calculator settings or history files.
3. Type a math question and select **Solve with AI**. The question is sent to the selected provider over HTTPS. AI answers can be wrong, so verify important calculations.

OpenAI-compatible endpoints can be configured with a base URL such as `https://api.example.com/v1`. Non-local endpoints must use HTTPS; HTTP is accepted only for loopback development servers.

## Google sign-in

Google sign-in is optional and saves a verified name, email, and Google account ID locally. It does not create an account on a calculator server, upload history, or enable cross-device sync. The identity token is used only to verify sign-in and is not saved.

To configure it:

1. In Google Cloud Console, create an OAuth client ID with application type **Desktop app** and configure the OAuth consent screen for your project. While the consent screen is in testing, add your Google account as a test user.
2. Copy the client ID into **AI Settings → Google OAuth Desktop client ID**. The client ID is public configuration; do not enter a client secret.
3. Select **Sign in with Google**. The app opens the system browser and completes sign-in through a temporary loopback callback protected with state, PKCE, and ID-token verification.

The local profile is stored in the same user settings file as the selected provider and model. Select **Sign out** to remove it from this computer.

## Run tests

```powershell
python -m unittest discover -s tests -v
```

GitHub Actions runs syntax checks and the test suite on Windows, macOS, and Linux for Python 3.10 and 3.13.

## Windows release

Push a version tag such as `v1.0.0` to trigger a Windows executable build and publish a GitHub Release containing `ModernCalculator.exe`. Install the build dependency locally with:

```powershell
python -m pip install -r requirements-dev.txt
python -m PyInstaller --noconfirm --clean --onefile --windowed --collect-all customtkinter --collect-all keyring --collect-all google.auth --collect-all google.oauth2 --collect-all requests --name ModernCalculator calc.py
```

The resulting executable is written to `dist\ModernCalculator.exe`.
