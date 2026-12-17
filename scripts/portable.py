"""Локальный запуск автономной сборки для Windows x64."""
import ctypes
import os
import secrets
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def postgres_path(root):
    # Утилиты PostgreSQL для Windows повторно запускают себя через ANSI API.
    if root.isascii():
        return Path(root)
    buf = ctypes.create_unicode_buffer(32768)
    size = ctypes.windll.kernel32.GetShortPathNameW(root, buf, len(buf))
    if 0 < size < len(buf) and buf.value.isascii():
        return Path(buf.value)
    raise SystemExit(r"Распакуйте проект в папку с латинским именем, например C:\MISPRIS.")


PG_ROOT = postgres_path(str(ROOT))
BIN = PG_ROOT / "runtime" / "postgres" / "bin"
STATE = PG_ROOT / "local"
DATA = STATE / "database"


def run(tool, *args, check=True):
    return subprocess.run([BIN / (tool + ".exe"), *args], check=check, cwd=PG_ROOT,
                          creationflags=subprocess.CREATE_NEW_PROCESS_GROUP).returncode


def main():
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    STATE.mkdir(exist_ok=True)
    password = STATE / "password"
    if not password.exists() and not DATA.exists():
        password.write_text(secrets.token_hex(24), encoding="ascii")
    secret = password.read_text(encoding="ascii").strip()
    if not (DATA / "PG_VERSION").exists():
        run("initdb", "-D", DATA, "-U", "postgres", "-A", "scram-sha-256",
            "--pwfile", password, "--locale=C", "-E", "UTF8")
    ctl = ("pg_ctl", "-D", DATA)
    if (DATA / "postmaster.pid").exists() and run(*ctl, "status", check=False) == 0:
        raise SystemExit("База уже запущена. Проверьте окно приложения.")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    run(*ctl, "-o", f"-p {port} -h 127.0.0.1", "-l", STATE / "postgres.log", "-w", "start")
    try:
        os.environ["DATABASE_URL"] = f"postgresql+psycopg2://postgres:{secret}@127.0.0.1:{port}/mispris_course_demo"
        from scripts.run_course import main as launch
        launch()
    finally:
        run(*ctl, "stop", "-m", "fast", "-w")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
