"""Capture non-secret run provenance and package completed or interrupted evidence."""
import hashlib
import json
import os
import shutil
import subprocess
import zipfile
from pathlib import Path


def executable(name: str) -> str:
    """Full path of a command-line tool, honouring Windows PATHEXT.

    On Windows the Azure CLI is `az.cmd`; `subprocess.run(["az", ...])` only looks
    for `az.exe` and fails. `shutil.which` finds the `.cmd` wrapper.
    """
    return shutil.which(name) or name


def write_json(path: Path, value) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def source_revision(root: Path) -> dict:
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, check=True,  # noqa: S603,S607
                                text=True, capture_output=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=normal"], cwd=root,  # noqa: S603,S607
                               check=True, text=True, capture_output=True).stdout.strip()
        return {"commit": commit, "dirty": bool(dirty)}
    except (OSError, subprocess.CalledProcessError):
        return {"commit": os.getenv("REGRAG_APPLICATION_COMMIT") or None, "dirty": None}


def seal(output: Path) -> Path:
    """No report is rewritten here. Hash exact bytes, then archive the directory."""
    files = {path.relative_to(output).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
             for path in sorted(output.rglob("*")) if path.is_file() and path.name != "checksums.json"}
    write_json(output / "checksums.json", {"algorithm": "sha256", "files": files})
    archive = output.with_name(output.name + ".zip")
    # Exclusive creation prevents accidental replacement of earlier paid evidence.
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as zipped:
        for path in sorted(output.rglob("*")):
            if path.is_file():
                zipped.write(path, output.name + "/" + path.relative_to(output).as_posix())
    return archive
