from __future__ import annotations

import argparse
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
VENV_DIR = ROOT / ".venv"
VENV_PYTHON = VENV_DIR / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
REQUIREMENTS = ROOT / "requirements.txt"
SERVER_SCRIPT = ROOT / "server.py"
BUILD_SCRIPT = ROOT / "build.py"
DIST_DIR = ROOT / "dist"
GENERATED_DIR = ROOT / "generated"
LOG_DIR = GENERATED_DIR / "logs"
PID_FILE = GENERATED_DIR / "server.pid"
SERVER_LOG_FILE = LOG_DIR / "server.log"
APP_HOST = "127.0.0.1"
APP_PORT = 8000
APP_URL = f"http://{APP_HOST}:{APP_PORT}"
HEALTH_URL = f"{APP_URL}/health"
PACKAGE_ITEMS = [
    "server.py",
    "config.py",
    "config",
    "services",
    "utils",
    "prompt",
    "langchain_agentic_search",
    "requirement_consistency_checker_agentic.py",
    "xml_error_summary.py",
    "web",
    "requirements.txt",
]


sys.path.insert(0, str(ROOT))
from config import MYSQL_SETTINGS  # noqa: E402


def _run(
    command: list[str], *, cwd: Path | None = None, check: bool = True
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=str(cwd or ROOT),
        check=check,
        text=True,
    )


def _venv_command(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return _run([str(VENV_PYTHON), *args], check=check)


def _has_working_pip() -> bool:
    if not VENV_PYTHON.exists():
        return False
    result = _venv_command("-m", "pip", "--version", check=False)
    return result.returncode == 0


def _recreate_venv() -> None:
    if VENV_DIR.exists():
        shutil.rmtree(VENV_DIR)
    _run([sys.executable, "-m", "venv", str(VENV_DIR)])


def _ensure_venv_with_pip() -> None:
    if not VENV_PYTHON.exists():
        _recreate_venv()
        return

    if _has_working_pip():
        return

    print(
        "[WARN] Virtual environment exists but pip is unavailable. Bootstrapping pip..."
    )
    ensurepip_result = _venv_command("-m", "ensurepip", "--upgrade", check=False)
    if ensurepip_result.returncode == 0 and _has_working_pip():
        print("[OK] pip bootstrapped with ensurepip")
        return

    print("[WARN] ensurepip did not recover pip. Recreating virtual environment...")
    _recreate_venv()

    if not _has_working_pip():
        raise RuntimeError(
            f"pip is still unavailable after recreating virtual environment: {VENV_DIR}"
        )


def _ensure_generated_dir() -> None:
    GENERATED_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)


def _write_pid(pid: int) -> None:
    _ensure_generated_dir()
    PID_FILE.write_text(str(pid), encoding="utf-8")


def _remove_pid_file() -> None:
    PID_FILE.unlink(missing_ok=True)


def _read_pid() -> int | None:
    if not PID_FILE.is_file():
        return None
    try:
        return int(PID_FILE.read_text(encoding="utf-8").strip())
    except Exception:
        return None


def _process_exists(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _find_pid_by_port() -> int | None:
    if os.name == "nt":
        result = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                (
                    f"(Get-NetTCPConnection -LocalPort {APP_PORT} -State Listen "
                    "-ErrorAction SilentlyContinue | Select-Object -First 1 "
                    "-ExpandProperty OwningProcess)"
                ),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        output = result.stdout.strip()
        return int(output) if output.isdigit() else None

    for command in (
        ["lsof", "-ti", f"tcp:{APP_PORT}"],
        ["fuser", f"{APP_PORT}/tcp"],
    ):
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        output = result.stdout.strip().split()
        for token in output:
            if token.isdigit():
                return int(token)
    return None


def _is_port_open(host: str, port: int, timeout_sec: float = 1.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout_sec):
            return True
    except OSError:
        return False


def _check_health(timeout_sec: float = 3.0) -> bool:
    try:
        with urllib.request.urlopen(HEALTH_URL, timeout=timeout_sec) as response:
            return response.status == 200
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def _mysql_service_candidates() -> list[str]:
    configured = os.getenv("MYSQL_SERVICE_NAME", "MySQL80").strip()
    if configured:
        return [item.strip() for item in configured.split(",") if item.strip()]
    return ["MySQL80", "MySQL", "mysql", "mysqld"]


def _can_auto_start_mysql() -> bool:
    return os.name == "nt" and MYSQL_SETTINGS.host in {"127.0.0.1", "localhost"}


def _try_start_mysql_service() -> str | None:
    if not _can_auto_start_mysql():
        return None

    for service_name in _mysql_service_candidates():
        query = subprocess.run(
            ["sc", "query", service_name],
            capture_output=True,
            text=True,
            check=False,
        )
        if query.returncode != 0:
            continue
        subprocess.run(
            ["sc", "start", service_name], capture_output=True, text=True, check=False
        )
        for _ in range(10):
            if _is_port_open(MYSQL_SETTINGS.host, MYSQL_SETTINGS.port, timeout_sec=1.0):
                return service_name
            time.sleep(1)
    return None


def ensure_mysql_ready(*, auto_start: bool) -> bool:
    if _is_port_open(MYSQL_SETTINGS.host, MYSQL_SETTINGS.port, timeout_sec=1.5):
        print(f"[OK] MySQL is reachable at {MYSQL_SETTINGS.host}:{MYSQL_SETTINGS.port}")
        return True

    if auto_start:
        service_name = _try_start_mysql_service()
        if service_name:
            print(f"[OK] Started MySQL service: {service_name}")
            return True

    print(
        "[ERROR] MySQL is not reachable at "
        f"{MYSQL_SETTINGS.host}:{MYSQL_SETTINGS.port}. "
        "Start MySQL first, or set MYSQL_SERVICE_NAME to allow automatic startup on Windows."
    )
    return False


def install_environment() -> int:
    print("[1/3] Checking virtual environment...")
    venv_existed = VENV_PYTHON.exists()
    _ensure_venv_with_pip()
    if venv_existed:
        print(f"[OK] Virtual environment is ready: {VENV_DIR}")
    else:
        print(f"[OK] Virtual environment created: {VENV_DIR}")

    print("[2/3] Upgrading pip...")
    _venv_command("-m", "pip", "install", "--upgrade", "pip")

    print("[3/3] Installing dependencies...")
    _venv_command("-m", "pip", "install", "-r", str(REQUIREMENTS))
    print("[OK] Dependencies installed")

    if _is_port_open(MYSQL_SETTINGS.host, MYSQL_SETTINGS.port, timeout_sec=1.0):
        print(f"[OK] MySQL is reachable at {MYSQL_SETTINGS.host}:{MYSQL_SETTINGS.port}")
    else:
        print(
            "[WARN] MySQL is not reachable at "
            f"{MYSQL_SETTINGS.host}:{MYSQL_SETTINGS.port}. "
            "Server startup will fail until MySQL is available."
        )
    return 0


def start_server(*, background: bool, auto_start_mysql: bool) -> int:
    if not VENV_PYTHON.exists():
        print(f"[ERROR] Python not found: {VENV_PYTHON}")
        print("[HINT] Run setup/install first.")
        return 1

    if not ensure_mysql_ready(auto_start=auto_start_mysql):
        return 1

    existing_pid = _find_pid_by_port() or _read_pid()
    if existing_pid and _process_exists(existing_pid):
        health = "ready" if _check_health() else "not ready"
        print(
            f"[INFO] Server is already running. PID: {existing_pid}. Health: {health}. URL: {APP_URL}"
        )
        return 0

    command = [str(VENV_PYTHON), "-u", str(SERVER_SCRIPT)]
    if background:
        _ensure_generated_dir()
        log_handle = SERVER_LOG_FILE.open("a", encoding="utf-8")
        kwargs: dict[str, object] = {
            "cwd": str(ROOT),
            "stdin": subprocess.DEVNULL,
            "stdout": log_handle,
            "stderr": subprocess.STDOUT,
            "start_new_session": True,
        }
        if os.name == "nt":
            kwargs["creationflags"] = (
                subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
            )
        process = subprocess.Popen(command, **kwargs)
        log_handle.close()
        _write_pid(process.pid)
        for _ in range(15):
            if _check_health():
                print(
                    f"[OK] Server started in background. PID: {process.pid}. URL: {APP_URL}"
                )
                print(f"[INFO] Background server log: {SERVER_LOG_FILE}")
                return 0
            time.sleep(1)
        print(
            f"[WARN] Process started with PID {process.pid}, but {HEALTH_URL} is not ready yet."
        )
        print(f"[INFO] Background server log: {SERVER_LOG_FILE}")
        return 2

    _remove_pid_file()
    print(f"[INFO] Starting server in foreground: {APP_URL}")
    return subprocess.call(command, cwd=str(ROOT))


def stop_server() -> int:
    port_pid = _find_pid_by_port()
    pid_file_pid = _read_pid()
    candidate_pids = [pid for pid in (port_pid, pid_file_pid) if pid]

    if not candidate_pids:
        _remove_pid_file()
        print(f"[INFO] No running server found on port {APP_PORT}.")
        return 0

    if os.name == "nt":
        stopped_any = False
        seen: set[int] = set()
        for pid in candidate_pids:
            if pid in seen:
                continue
            seen.add(pid)
            result = subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode == 0:
                stopped_any = True
        if not stopped_any:
            _remove_pid_file()
            print(f"[INFO] No running server found on port {APP_PORT}.")
            return 0
    else:
        pid = candidate_pids[0]
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
        for _ in range(5):
            if not _process_exists(pid):
                break
            time.sleep(1)
        if _process_exists(pid):
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass

    target_pid = port_pid or pid_file_pid or 0
    for _ in range(5):
        current_port_pid = _find_pid_by_port()
        if current_port_pid is None and (not target_pid or not _process_exists(target_pid)):
            _remove_pid_file()
            print(f"[OK] Server stopped. PID: {target_pid or 'unknown'}")
            return 0
        time.sleep(1)

    print(f"[WARN] Failed to stop server on port {APP_PORT}.")
    return 1


def show_status() -> int:
    pid = _find_pid_by_port() or _read_pid()
    if not pid or not _process_exists(pid):
        print(f"[INFO] Server is not running on port {APP_PORT}.")
        return 1

    if _check_health():
        print(f"[OK] Server is running. PID: {pid}. URL: {APP_URL}")
        return 0

    print(
        f"[WARN] Port {APP_PORT} is in use by PID {pid}, but {HEALTH_URL} is not ready."
    )
    return 2


def build_package() -> int:
    if not VENV_PYTHON.exists():
        print("[ERROR] Virtual environment is missing. Run setup/install first.")
        return 1
    print("[INFO] Running PyInstaller build...")
    return subprocess.call([str(VENV_PYTHON), str(BUILD_SCRIPT)], cwd=str(ROOT))


def stage_runtime_files() -> int:
    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
    DIST_DIR.mkdir(parents=True, exist_ok=True)

    for item_name in PACKAGE_ITEMS:
        src = ROOT / item_name
        dest = DIST_DIR / item_name
        if src.is_dir():
            shutil.copytree(src, dest)
        elif src.is_file():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)

    (DIST_DIR / "generated" / "files").mkdir(parents=True, exist_ok=True)
    (DIST_DIR / "generated" / "reports").mkdir(parents=True, exist_ok=True)
    print(f"[OK] Runtime files staged at: {DIST_DIR}")
    return 0


def handle_setup(mode: str) -> int:
    if mode == "install":
        return install_environment()
    if mode == "start":
        install_code = install_environment()
        if install_code != 0:
            return install_code
        return start_server(background=True, auto_start_mysql=True)
    if mode == "build":
        install_code = install_environment()
        if install_code != 0:
            return install_code
        return build_package()
    print(f"[ERROR] Unknown setup mode: {mode}")
    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Project management commands.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    setup_parser = subparsers.add_parser(
        "setup", help="Install dependencies or run setup flows."
    )
    setup_parser.add_argument(
        "mode", nargs="?", default="install", choices=["install", "start", "build"]
    )

    start_parser = subparsers.add_parser("start", help="Start the FastAPI server.")
    start_parser.add_argument("mode", nargs="?", default="bg", choices=["bg", "fg"])
    start_parser.add_argument("--skip-mysql-auto-start", action="store_true")

    subparsers.add_parser("stop", help="Stop the FastAPI server.")
    subparsers.add_parser("status", help="Show server status.")
    subparsers.add_parser(
        "build", help="Build the executable package with PyInstaller."
    )
    subparsers.add_parser("package", help="Stage runtime files into dist/.")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "setup":
        return handle_setup(args.mode)
    if args.command == "start":
        return start_server(
            background=args.mode != "fg",
            auto_start_mysql=not args.skip_mysql_auto_start,
        )
    if args.command == "stop":
        return stop_server()
    if args.command == "status":
        return show_status()
    if args.command == "build":
        return build_package()
    if args.command == "package":
        return stage_runtime_files()

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
