"""Run the current legacy source against a fresh Firestore emulator."""
import argparse
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("emulator", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    project = "demo-achadinhos-jr"
    with TemporaryDirectory(prefix="filiauto-legacy-") as directory:
        sandbox = Path(directory)
        for source in [*root.glob("*.py"), root / "firestore.rules"]:
            shutil.copyfile(source, sandbox / source.name)
        (sandbox / "tests").mkdir()
        for source in (root / "tests").glob("test_*.py"):
            shutil.copyfile(source, sandbox / "tests" / source.name)
        for source in sorted(root.glob("*.cjs")):
            subprocess.run(["node", "--check", source], check=True)
        for folder in ("painel", "extensao-chrome", "artes-jr"):
            for source in sorted((root / folder).rglob("*.js")):
                subprocess.run(["node", "--check", source], check=True)
        print("Sintaxe JavaScript/CJS validada.", flush=True)

        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        command = [
            "java", "-jar", str(args.emulator.resolve()), "--host", "127.0.0.1",
            "--port", str(port), "--project_id", project, "--single_project_mode",
            "--single_project_mode_error", "--rules", "firestore.rules",
        ]
        # Java uses the caller's normal runtime. The test child receives no cloud or provider credentials.
        import os

        env = {key: os.environ[key] for key in ("SYSTEMROOT", "PATH", "TEMP", "TMP") if key in os.environ}
        env.update(
            FIREBASE_PROJECT_ID=project,
            FIRESTORE_EMULATOR_HOST=f"127.0.0.1:{port}",
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONUTF8="1",
        )
        with (sandbox / "emulator.log").open("w+", encoding="utf-8") as log:
            with subprocess.Popen(command, cwd=sandbox, stdout=log, stderr=subprocess.STDOUT) as emulator:
                try:
                    deadline = time.monotonic() + 20
                    while time.monotonic() < deadline and emulator.poll() is None:
                        try:
                            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                                break
                        except OSError:
                            time.sleep(0.2)
                    else:
                        log.seek(0)
                        raise RuntimeError("FireStore Emulator indisponível:\n" + log.read()[-3000:])
                    subprocess.run(
                        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                        cwd=sandbox, env=env, check=True,
                    )
                finally:
                    emulator.terminate()
                    emulator.wait(timeout=10)


if __name__ == "__main__":
    main()
