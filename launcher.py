import os
import subprocess
import sys
import time
from pathlib import Path

from utils.api_server import run_api
from utils.app_paths import DATA_DIR_ENV

APP_ROOT = Path(sys.executable).resolve().parent if getattr(
    sys, "frozen", False
) else Path(__file__).resolve().parent



def _run_api():
    os.chdir(APP_ROOT)
    if getattr(sys, "frozen", False):
        os.environ[DATA_DIR_ENV] = str(APP_ROOT)
    run_api()

def _child_command(mode):
    if getattr(sys, "frozen", False):
        return [sys.executable, mode]
    return [sys.executable, str(Path(__file__).resolve()), mode]

def _stop_processes(processes):
    for process in processes:
        if process.poll() is None:
            process.terminate()

    for process in processes:
        if process.poll() is None:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

def _run_services():
    os.chdir(APP_ROOT)
    processes = [
        subprocess.Popen(_child_command("--api")),
        # subprocess.Popen(_child_command("--streamlit")),
    ]

    try:
        while True:
            for process in processes:
                exit_code = process.poll()
                if exit_code is not None:
                    raise SystemExit(exit_code or 1)
            time.sleep(0.5)
    finally:
        _stop_processes(processes)


def main():
    if len(sys.argv) > 1:
        mode = sys.argv[1]
        if mode == "--api":
            _run_api()
            return
        if mode == "--streamlit":
            raise SystemExit("Streamlit mode is no longer supported.")
            return
        raise SystemExit(f"Unknown option: {mode}")

    try:
        _run_services()
    except KeyboardInterrupt:
        pass

if __name__ == "__main__":
    main()
