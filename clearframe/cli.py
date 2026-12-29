from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import socket
import sys
import threading
import time
import webbrowser

import httpx
import uvicorn

from clearframe import __app_name__, __version__
from clearframe.config import DEFAULT_PORT, AppPaths
from clearframe.engines import (
    EngineError,
    detect_platform,
    ensure_all_engines,
    get_engines_status,
)
from clearframe.server import create_app


def _is_port_free(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) != 0


def find_free_port(preferred: int = DEFAULT_PORT, host: str = "127.0.0.1") -> int:
    for candidate in range(preferred, preferred + 50):
        if _is_port_free(candidate, host):
            return candidate
    raise RuntimeError(f"No free port available in range {preferred}-{preferred + 49}.")


def _write_server_state(paths: AppPaths, port: int) -> None:
    payload = {"pid": os.getpid(), "port": port, "host": "127.0.0.1"}
    paths.pid_path.write_text(json.dumps(payload), encoding="utf-8")


def _clear_server_state(paths: AppPaths) -> None:
    try:
        if paths.pid_path.is_file():
            data = json.loads(paths.pid_path.read_text(encoding="utf-8"))
            if data.get("pid") == os.getpid():
                paths.pid_path.unlink(missing_ok=True)
    except (OSError, json.JSONDecodeError):
        pass


def cmd_setup(force: bool = False) -> int:
    paths = AppPaths.resolve()
    print(f"[{__app_name__}] Setting up processing engines in {paths.engines_dir}...")
    try:
        installed = ensure_all_engines(paths, force=force, progress_cb=print)
    except EngineError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    for name, path in installed.items():
        print(f"  [OK] {name}: {path}")
    return 0


def cmd_doctor() -> int:
    paths = AppPaths.resolve()
    os_key, arch_key = detect_platform()
    print(f"{__app_name__} v{__version__} Doctor")
    print(f"  Python    : {sys.version.split()[0]}")
    print(f"  Platform  : {os_key}/{arch_key}")
    print(f"  Data dir  : {paths.data_dir}")

    ok = True
    try:
        test_file = paths.data_dir / ".write_check"
        test_file.write_text("ok", encoding="utf-8")
        test_file.unlink()
        print("  Writable  : yes")
    except OSError as exc:
        print(f"  Writable  : NO ({exc})")
        ok = False

    engines = get_engines_status(paths)
    for name, info in engines.items():
        state = "installed" if info.get("installed") else "missing"
        ver = info.get("version") or "-"
        print(f"  Engine[{name}] : {state} ({ver})")
        if not info.get("installed"):
            ok = False

    exiftool = shutil.which("exiftool")
    print(f"  ExifTool  : {exiftool or 'not found (pure-Python JPEG EXIF preservation active)'}")
    print(f"  Port {DEFAULT_PORT} : {'free' if _is_port_free(DEFAULT_PORT) else 'in use'}")
    if not ok:
        print("\nRun `clearframe setup` to install/repair engines.")
        return 1
    return 0


def cmd_stop() -> int:
    paths = AppPaths.resolve()
    if not paths.pid_path.is_file():
        print(f"[{__app_name__}] No running ClearFrame server recorded.")
        return 0
    try:
        data = json.loads(paths.pid_path.read_text(encoding="utf-8"))
        pid = int(data["pid"])
    except (OSError, KeyError, ValueError, json.JSONDecodeError):
        paths.pid_path.unlink(missing_ok=True)
        print(f"[{__app_name__}] Cleared stale server state.")
        return 0

    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        paths.pid_path.unlink(missing_ok=True)
        print(f"[{__app_name__}] Server process {pid} already exited.")
        return 0
    except PermissionError as exc:
        print(f"[ERROR] Unable to stop process {pid}: {exc}", file=sys.stderr)
        return 1

    for _ in range(30):
        try:
            os.kill(pid, 0)
            time.sleep(0.15)
        except ProcessLookupError:
            paths.pid_path.unlink(missing_ok=True)
            print(f"[{__app_name__}] Stopped ClearFrame server (PID {pid}).")
            return 0

    print(f"[{__app_name__}] Sent SIGTERM to PID {pid}.")
    return 0


def _wait_and_open_browser(url: str, open_browser: bool, stop_flag: threading.Event) -> None:
    health_url = f"{url}/api/health"
    for _ in range(80):
        if stop_flag.is_set():
            return
        try:
            resp = httpx.get(health_url, timeout=0.8)
            if resp.status_code == 200:
                print("")
                print(f"  ClearFrame ready: {url}")
                print("  Press Ctrl+C to stop.")
                print("")
                if open_browser:
                    webbrowser.open(url)
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.2)


def cmd_serve(port: int, no_browser: bool) -> int:
    paths = AppPaths.resolve()
    try:
        ensure_all_engines(paths, force=False, progress_cb=print)
    except EngineError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    chosen_port = find_free_port(port)
    if chosen_port != port:
        print(f"[{__app_name__}] Port {port} is busy; binding 127.0.0.1:{chosen_port}.")

    url = f"http://127.0.0.1:{chosen_port}"
    _write_server_state(paths, chosen_port)
    app = create_app(paths)
    config = uvicorn.Config(app, host="127.0.0.1", port=chosen_port, log_level="warning")
    server = uvicorn.Server(config)

    stop_flag = threading.Event()
    helper = threading.Thread(
        target=_wait_and_open_browser,
        args=(url, not no_browser and not os.environ.get("CLEARFRAME_NO_BROWSER"), stop_flag),
        daemon=True,
    )
    helper.start()

    try:
        server.run()
    finally:
        stop_flag.set()
        _clear_server_state(paths)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="clearframe",
        description="ClearFrame — Local offline dashboard and CLI for visible watermark removal.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"Preferred localhost port (default: {DEFAULT_PORT})",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not automatically open the dashboard in a web browser",
    )

    sub = parser.add_subparsers(dest="command")
    setup_p = sub.add_parser("setup", help="Download and SHA-256 verify processing engines")
    setup_p.add_argument("--force", action="store_true", help="Re-download engines even if present")
    sub.add_parser("doctor", help="Check system environment, data dir, and engine health")
    sub.add_parser("stop", help="Stop a running ClearFrame server instance")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "setup":
        return cmd_setup(force=bool(args.force))
    if args.command == "doctor":
        return cmd_doctor()
    if args.command == "stop":
        return cmd_stop()
    return cmd_serve(port=int(args.port), no_browser=bool(args.no_browser))


if __name__ == "__main__":
    raise SystemExit(main())
