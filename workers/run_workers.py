"""Run the job workers for several processes at once, each in its own Python process.

Usage:
    python workers/run_workers.py                       # incident, customer-tracing, coffee-shop
    python workers/run_workers.py incident customer-tracing

Each package has its own workers.py, so they run as separate processes rather
than being imported together. Ctrl+C stops them all. CAMUNDA_ENV is passed through.
"""

import argparse
import signal
import subprocess
import sys
import time

from camunda_config import WORKERS_DIR, CamundaConfigError, load_camunda_environment

PACKAGES = ("incident", "customer-tracing", "coffee-shop")


def main(packages: list[str]) -> int:
    # Fail fast with one clear message instead of one per child process.
    try:
        profile = load_camunda_environment()
    except CamundaConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 1

    # Treat SIGTERM (e.g. from `timeout` or a container stop) like Ctrl+C so children are stopped too.
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))

    print(f"Starting workers ({profile}): {', '.join(packages)}", flush=True)
    children = {
        name: subprocess.Popen([sys.executable, str(WORKERS_DIR / name / "main.py")])
        for name in packages
    }
    try:
        while True:
            for name, child in children.items():
                code = child.poll()
                if code is not None:
                    print(f"{name} workers exited with code {code}; stopping the rest.", file=sys.stderr)
                    return code or 1
            time.sleep(0.5)
    except KeyboardInterrupt:
        return 0
    finally:
        for child in children.values():
            if child.poll() is None:
                if sys.platform == "win32":
                    child.terminate()
                else:
                    child.send_signal(signal.SIGINT)
        for child in children.values():
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.kill()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("packages", nargs="*", choices=PACKAGES, metavar="PACKAGE")
    args = parser.parse_args()
    sys.exit(main(args.packages or list(PACKAGES)))
