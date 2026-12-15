"""One command local launch with a prebuilt client. Do not require Node after build."""

import os
import subprocess
import sys
import venv
from pathlib import Path

root = Path(__file__).resolve().parent
os.chdir(root)
if not (root / "dist/index.html").exists():
    subprocess.run(["npm.cmd" if os.name == "nt" else "npm", "ci"], check=True)
    subprocess.run(
        ["npm.cmd" if os.name == "nt" else "npm", "run", "build"], check=True
    )
if sys.prefix == sys.base_prefix:
    path = root / ".venv"
    py = path / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not py.exists():
        venv.create(path, with_pip=True)
    lock = root / "requirements.lock"
    stamp = path / ".meridian-lock"
    if not stamp.exists() or stamp.read_bytes() != lock.read_bytes():
        subprocess.run([str(py), "-m", "pip", "install", "-r", str(lock)], check=True)
        stamp.write_bytes(lock.read_bytes())
    sys.exit(subprocess.call([str(py), __file__]))
os.environ.setdefault("LOKY_MAX_CPU_COUNT", "4")
import uvicorn  # noqa: E402  # Installed by the bootstrap above.

port = int(os.environ.get("MERIDIAN_PORT", "8742"))
print(f"Meridian V2.2 · Open http://127.0.0.1:{port}/#review")
uvicorn.run("meridian.api:app", host="127.0.0.1", port=port, access_log=False)
