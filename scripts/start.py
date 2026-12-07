import os
import subprocess
import sys
import venv
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main():
    environment = ROOT / ".venv"
    interpreter = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    npm = "npm.cmd" if os.name == "nt" else "npm"
    if not interpreter.is_file():
        venv.EnvBuilder(with_pip=True).create(environment)
    subprocess.run([interpreter, "-m", "pip", "install", "-r", "requirements.txt"], cwd=ROOT, check=True)
    subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=ROOT / "frontend", check=True)
    subprocess.run([npm, "run", "build"], cwd=ROOT / "frontend", check=True)
    try:
        return subprocess.call([interpreter, "-m", "uvicorn", "backend.app:app", "--host", "127.0.0.1",
                                *sys.argv[1:]], cwd=ROOT)
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
