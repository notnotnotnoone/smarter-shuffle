"""Start Smarter Shuffle. Installs what it needs the first time, then opens the terminal setup.

    python start.py            (on Windows you can just double-click Start.bat)
    python start.py --web      use the browser setup page instead
"""

import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
VENV = os.path.join(ROOT, ".venv")
PYTHON = os.path.join(VENV, "Scripts" if os.name == "nt" else "bin", "python.exe" if os.name == "nt" else "python")
REQUIREMENTS = os.path.join(ROOT, "requirements.txt")
STAMP = os.path.join(VENV, "installed-requirements.txt")


def prepare() -> None:
    """Make a private Python environment and (re)install only when requirements change."""
    with open(REQUIREMENTS, "rb") as f:
        wanted = hashlib.sha256(f.read()).hexdigest()
    # An environment whose Python was since removed or moved has to be rebuilt.
    works = os.path.isfile(PYTHON) and subprocess.run([PYTHON, "-c", ""], capture_output=True).returncode == 0
    try:
        with open(STAMP, encoding="utf-8") as f:
            if works and f.read() == wanted:
                return
    except OSError:
        pass

    print("\n  Getting Smarter Shuffle ready. This happens once and takes a few minutes.\n", flush=True)
    if not works:
        subprocess.run([sys.executable, "-m", "venv", "--clear", VENV], check=True)
    if subprocess.run([PYTHON, "-m", "pip", "--version"], capture_output=True).returncode:
        subprocess.run([PYTHON, "-m", "ensurepip", "--upgrade"], check=True)
    subprocess.run([PYTHON, "-m", "pip", "install", "--disable-pip-version-check", "-r", REQUIREMENTS],
                   check=True)
    with open(STAMP, "w", encoding="utf-8") as f:
        f.write(wanted)


def main() -> int:
    if sys.version_info < (3, 11):
        print(f"Smarter Shuffle needs Python 3.11 or newer (this is {sys.version.split()[0]}).\n"
              "Get it from https://www.python.org/downloads/ and try again.")
        return 1
    try:
        prepare()
    except (subprocess.CalledProcessError, OSError) as exc:
        print(f"\nInstalling failed: {exc}\nThe reason is in the lines above. "
              "Check your internet connection and run it again.")
        return 1
    try:
        return subprocess.run([PYTHON, "-m", "shuffle", *sys.argv[1:]], cwd=ROOT).returncode
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
