from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import socket
import sqlite3
import sys
import threading
import time
import webbrowser
from pathlib import Path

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
from clearframe.media_editor import get_media_tools_status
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


def _is_pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _read_running_server(paths: AppPaths) -> tuple[int, int] | None:
    """Return (pid, port) if a recorded GeminiClearFrame server process is alive and healthy."""
    if not paths.pid_path.is_file():
        return None
    try:
        data = json.loads(paths.pid_path.read_text(encoding="utf-8"))
        pid = int(data["pid"])
        port = int(data["port"])
    except (OSError, KeyError, ValueError, json.JSONDecodeError):
        paths.pid_path.unlink(missing_ok=True)
        return None

    if not _is_pid_alive(pid):
        paths.pid_path.unlink(missing_ok=True)
        return None

    try:
        resp = httpx.get(f"http://127.0.0.1:{port}/api/health", timeout=0.8)
        if resp.status_code == 200 and resp.json().get("app") == __app_name__:
            return (pid, port)
    except (httpx.HTTPError, ValueError):
        pass
    return None


def _write_server_state(paths: AppPaths, port: int) -> None:
    payload = {"pid": os.getpid(), "port": port, "host": "127.0.0.1"}
    tmp_path = paths.pid_path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(payload), encoding="utf-8")
    tmp_path.replace(paths.pid_path)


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

    try:
        free_gb = shutil.disk_usage(paths.data_dir).free / (1024**3)
        print(f"  Disk free : {free_gb:.2f} GB")
    except OSError:
        print("  Disk free : unknown")

    engines = get_engines_status(paths)
    for name, info in engines.items():
        state = "installed" if info.get("installed") else "missing"
        ver = info.get("version") or "-"
        print(f"  Engine[{name}] : {state} ({ver})")
        if not info.get("installed"):
            ok = False

    exiftool = shutil.which("exiftool")
    tools = get_media_tools_status()
    ffmpeg_status = tools["ffmpeg"]["path"] or "not found (required for video edit/upscale)"
    ffprobe_status = tools["ffprobe"]["path"] or "not found (optional video probe)"
    cv_ver = (tools.get("opencv") or {}).get("version") or "unavailable"
    web_index = Path(__file__).resolve().parent / "web" / "index.html"
    print(f"  Pillow    : {tools['pillow']['version']} (image clarity & 1K-4K scaling)")
    print(f"  OpenCV    : {cv_ver} (LAB CLAHE, bilateral denoise & modular inpaint)")
    print(f"  FFmpeg    : {ffmpeg_status}")
    print(f"  FFprobe   : {ffprobe_status}")
    print(f"  ExifTool  : {exiftool or 'not found (pure-Python JPEG/PNG/C2PA scanner active)'}")
    print(f"  SQLite    : {sqlite3.sqlite_version}")
    print(f"  Web UI    : {'ready' if web_index.is_file() else 'missing build'}")
    print(f"  Port {DEFAULT_PORT} : {'free' if _is_port_free(DEFAULT_PORT) else 'in use'}")
    if not ok:
        print("\nRun `geminiclearframe setup` to install/repair engines.")
        return 1
    return 0


def cmd_stop() -> int:
    paths = AppPaths.resolve()
    if not paths.pid_path.is_file():
        print(f"[{__app_name__}] No running {__app_name__} server recorded.")
        return 0
    try:
        data = json.loads(paths.pid_path.read_text(encoding="utf-8"))
        pid = int(data["pid"])
        port = int(data["port"])
    except (OSError, KeyError, ValueError, json.JSONDecodeError):
        paths.pid_path.unlink(missing_ok=True)
        print(f"[{__app_name__}] Cleared stale server state.")
        return 0

    if not _is_pid_alive(pid):
        paths.pid_path.unlink(missing_ok=True)
        print(f"[{__app_name__}] Server process {pid} already exited.")
        return 0

    # Verify PID actually owns a healthy GeminiClearFrame instance before signalling
    verified_owner = False
    try:
        resp = httpx.get(f"http://127.0.0.1:{port}/api/health", timeout=1.0)
        if resp.status_code == 200 and resp.json().get("app") == __app_name__:
            verified_owner = True
    except (httpx.HTTPError, ValueError):
        verified_owner = False

    if not verified_owner:
        paths.pid_path.unlink(missing_ok=True)
        print(
            f"[{__app_name__}] Server on port {port} is not responding as {__app_name__}; "
            "cleared stale server state."
        )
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
        if not _is_pid_alive(pid):
            paths.pid_path.unlink(missing_ok=True)
            print(f"[{__app_name__}] Stopped {__app_name__} server (PID {pid}).")
            return 0
        time.sleep(0.15)

    print(f"[{__app_name__}] Sent SIGTERM to PID {pid}.")
    return 0


def _wait_and_open_browser(
    url: str,
    open_browser: bool,
    data_dir: str,
    stop_flag: threading.Event,
) -> None:
    health_url = f"{url}/api/health"
    for _ in range(80):
        if stop_flag.is_set():
            return
        try:
            resp = httpx.get(health_url, timeout=0.8)
            if resp.status_code == 200:
                print("")
                print(f"  {__app_name__} v{__version__} is live!")
                print(f"  Frontend + Backend : {url}")
                print(f"  Data directory     : {data_dir}")
                print("  Press Ctrl+C to stop (or run `geminiclearframe stop`).")
                print("")
                if open_browser:
                    webbrowser.open(url)
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.2)


def cmd_serve(port: int | None, no_browser: bool) -> int:
    paths = AppPaths.resolve()
    should_open = not (
        no_browser
        or os.environ.get("GEMINICLEARFRAME_NO_BROWSER")
        or os.environ.get("CLEARFRAME_NO_BROWSER")
    )
    requested_port = port if port is not None else DEFAULT_PORT

    running = _read_running_server(paths)
    if running is not None and (port is None or running[1] == requested_port):
        existing_pid, existing_port = running
        existing_url = f"http://127.0.0.1:{existing_port}"
        print(f"[{__app_name__}] Already running (PID {existing_pid}) at {existing_url}")
        print(f"[{__app_name__}] Run `geminiclearframe stop` to shut it down.")
        if should_open:
            webbrowser.open(existing_url)
        return 0

    print(f"[{__app_name__}] Preparing processing engines and local server...")
    try:
        ensure_all_engines(paths, force=False, progress_cb=print)
    except EngineError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    chosen_port = find_free_port(requested_port)
    if chosen_port != requested_port:
        print(f"[{__app_name__}] Port {requested_port} is busy; binding 127.0.0.1:{chosen_port}.")

    url = f"http://127.0.0.1:{chosen_port}"
    _write_server_state(paths, chosen_port)
    app = create_app(paths)
    config = uvicorn.Config(app, host="127.0.0.1", port=chosen_port, log_level="warning")
    server = uvicorn.Server(config)

    stop_flag = threading.Event()
    helper = threading.Thread(
        target=_wait_and_open_browser,
        args=(url, should_open, str(paths.data_dir), stop_flag),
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
        prog="geminiclearframe",
        description=(
            "GeminiClearFrame — Start the local backend & web dashboard in one command, "
            "usable from any directory (also aliased as `clearframe`)."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help=f"Preferred localhost port (default: {DEFAULT_PORT})",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not automatically open the dashboard in a web browser",
    )

    sub = parser.add_subparsers(dest="command")
    start_p = sub.add_parser(
        "start",
        help="Start GeminiClearFrame backend + frontend dashboard (default command)",
    )
    start_p.add_argument(
        "--port",
        type=int,
        default=argparse.SUPPRESS,
        help=f"Preferred localhost port (default: {DEFAULT_PORT})",
    )
    start_p.add_argument(
        "--no-browser",
        action="store_true",
        default=argparse.SUPPRESS,
        help="Do not automatically open the dashboard in a web browser",
    )

    setup_p = sub.add_parser("setup", help="Download and SHA-256 verify processing engines")
    setup_p.add_argument("--force", action="store_true", help="Re-download engines even if present")
    sub.add_parser("doctor", help="Check system environment, data dir, and engine health")
    sub.add_parser("stop", help="Stop a running GeminiClearFrame server instance")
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
    return cmd_serve(port=args.port, no_browser=bool(args.no_browser))


if __name__ == "__main__":
    raise SystemExit(main())
