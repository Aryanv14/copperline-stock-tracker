"""Build a self-contained Python backend for the current host OS."""
import os
import pathlib
import shutil
import subprocess
import sys

root = pathlib.Path(__file__).resolve().parents[1]
dest = root / "electron" / "resources" / "python-runtime"
dest.parent.mkdir(parents=True, exist_ok=True)
python = pathlib.Path(sys.executable)
venv_python = root / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
if venv_python.exists():
    python = venv_python
subprocess.check_call([str(python), "-m", "pip", "install", "pyinstaller"])
subprocess.check_call([str(python), "-m", "PyInstaller", "--clean", "--noconfirm", "--onedir", "--name", "copperline-service", "--distpath", str(dest.parent), "--workpath", str(root / "build" / "python"), "--specpath", str(root / "build" / "python"), str(root / "service.py")], cwd=root)
bundle = dest.parent / "copperline-service"
if dest.exists():
    shutil.rmtree(dest)
bundle.rename(dest)
name = "copperline-service.exe" if os.name == "nt" else "copperline-service"
launcher = dest / name
if not launcher.exists():
    raise SystemExit(f"Missing backend executable: {launcher}")
print(f"Built {launcher}")
