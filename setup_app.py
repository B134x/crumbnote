"""Sets Crumbnote up: its own packages from the locked list, then the speech model. Run: python setup_app.py"""
import shutil
import subprocess
import sys
import venv
from pathlib import Path

HERE = Path(__file__).resolve().parent
FFMPEG = {"win32": "winget install ffmpeg", "darwin": "brew install ffmpeg"}


def main():
    if sys.version_info[:2] != (3, 12):
        sys.exit(f"Crumbnote needs Python 3.12. This is {sys.version.split()[0]}.")
    try:
        import tkinter  # noqa: F401
    except ImportError:
        sys.exit("Python's window toolkit is missing. Mac: brew install python-tk@3.12. Linux: install python3-tk.")
    env = HERE / ".venv"
    python = env / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if not python.exists():
        venv.create(env, with_pip=True)
    # Once set up for a graphics card, running this again keeps it that way.
    card = sys.platform == "win32" and ("--gpu" in sys.argv or any(env.glob("Lib/site-packages/onnxruntime_directml-*")))
    pip = [python, "-m", "pip"]
    install = [*pip, "install", "--only-binary=:all:", "--require-hashes"]
    subprocess.run([*install, "-r", HERE / "requirements.lock"], check=True)
    if card:  # the card version of onnxruntime lives in the same folder as the plain one, so both go first
        subprocess.run([*pip, "uninstall", "-y", "onnxruntime", "onnxruntime-directml"], check=True)
        locks = ["requirements-gpu.lock"] + (["requirements-nvidia.lock"] if shutil.which("nvidia-smi") else [])
        subprocess.run([*install, "--no-deps", *(part for name in locks for part in ("-r", HERE / name))], check=True)
    subprocess.run([python, HERE / "get_model.py"], check=True)
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        print("Still needed: ffmpeg.", FFMPEG.get(sys.platform, "Install it with your package manager."))
    print("Ready. Open " + ("Crumbnote.bat" if sys.platform == "win32" else "Crumbnote.command") + ".")


if __name__ == "__main__":
    main()
