"""Сборка чистого архива из текущего окружения Windows без пользовательской базы."""
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
VENV = ROOT / ".venv"
PY = Path(sys.base_prefix)
PG = VENV / "pg17" / "package"


def tree(archive, folder, prefix, exclude=()):
    for path in folder.rglob("*"):
        rel = path.relative_to(folder)
        if not path.is_file() or "__pycache__" in rel.parts or rel.parts[0] in exclude:
            continue
        if path.suffix not in {".pyc", ".pyo"}:
            archive.write(path, Path(prefix) / rel)


def write_archive(path, portable):
    with ZipFile(path, "w", ZIP_DEFLATED, compresslevel=5) as z:
        for folder in ("src", "alembic", "scripts", "data", "tests"):
            tree(z, ROOT / folder, folder)
        for file in ("COURSE.md", "requirements.txt", "alembic.ini", "pytest.ini", ".env.example"):
            z.write(ROOT / file, file)
        if not portable:
            z.write(ROOT / "START_COURSE.cmd", "START_COURSE.cmd")
            return
        z.writestr("START_COURSE.cmd", '@echo off\r\ncd /d "%~dp0"\r\nruntime\\python.exe -I -B -X utf8 scripts\\portable.py\r\nif errorlevel 1 pause\r\n')
        for file in ("python.exe", "python3.dll", "python314.dll", "vcruntime140.dll",
                     "vcruntime140_1.dll", "LICENSE.txt"):
            z.write(PY / file, "runtime/" + file)
        tree(z, PY / "DLLs", "runtime/DLLs")
        tree(z, PY / "Lib", "runtime/Lib", ("site-packages", "test", "idlelib", "ensurepip"))
        tree(z, VENV / "Lib/site-packages", "runtime/Lib/site-packages", ("pip", "playwright"))
        tree(z, PG / "native", "runtime/postgres")
        z.write(PG / "LICENSE.md", "runtime/postgres/LICENSE.md")


def build(portable):
    name = "coursework-windows" if portable else "coursework-source"
    output = ROOT.parent / (name + ".zip")
    with NamedTemporaryFile(dir=output.parent, suffix=".tmp", delete=False) as handle:
        staging = Path(handle.name)
    try:
        write_archive(staging, portable)
        with ZipFile(staging) as archive:
            broken = archive.testzip()
        if broken:
            raise RuntimeError(f"Файл повреждён при сборке: {broken}")
        staging.replace(output)
    finally:
        staging.unlink(missing_ok=True)


if __name__ == "__main__":
    build(False)
    build(True)
