"""Execute an explicit command in a disposable Docker workspace."""

import json
import math
import shutil
import subprocess
import tarfile
import tempfile
import time
import uuid
from pathlib import Path

from patchtrials.trace import FORMAT

OUTPUT_LIMIT = 64 * 1024


def run_container(
    workspace: Path,
    command: list[str],
    *,
    image: str = "python:3.12-slim",
    timeout: float = 30,
    trusted_suite: Path | None = None,
) -> dict:
    workspace = workspace.resolve()
    if not workspace.is_dir():
        raise ValueError("Workspace must be an existing directory")
    if not command or any(not isinstance(part, str) or not part or "\x00" in part for part in command):
        raise ValueError("Command must contain nonempty argument strings")
    if not isinstance(image, str) or not image.strip() or "\x00" in image:
        raise ValueError("Image must be a nonempty Docker image reference")
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("Timeout must be a positive finite number")
    if trusted_suite is not None:
        trusted_suite = trusted_suite.resolve()
        if not trusted_suite.is_dir() or workspace.stat().st_uid == 0:
            raise ValueError(
                "Protected test execution requires a suite directory and a non-root workspace owner"
            )
        for path in [trusted_suite, *trusted_suite.rglob("*")]:
            if path.is_symlink() or not (path.is_dir() or path.is_file()) or path.stat().st_mode & 0o022:
                raise ValueError(
                    "Protected suite must contain regular files/directories without group/world write access"
                )
    docker = shutil.which("docker")
    if docker is None:
        raise RuntimeError("Docker CLI is unavailable. This command requires a running Docker engine.")
    ownership = workspace.stat()
    user = f"{ownership.st_uid}:{ownership.st_gid}"
    workdir = f"/workspace/{workspace.name}"

    def control(arguments: list[str], *, stdin=None) -> str:
        result = subprocess.run(
            [docker, *arguments],
            stdin=stdin,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )
        if result.returncode:
            raise RuntimeError(
                f"docker {arguments[0]} failed: {result.stderr.strip() or result.stdout.strip()}"
            )
        return result.stdout.strip()

    name = f"patchtrials-{uuid.uuid4().hex}"
    started = time.monotonic()
    exit_code = None
    status = "infrastructure_error"
    error = None
    cleanup_error = None
    with tempfile.TemporaryFile() as log:
        try:
            control(
                [
                    "create",
                    "--name",
                    name,
                    "--label",
                    "app=patchtrials",
                    "--pull",
                    "never",
                    "--network",
                    "none",
                    "--cpus",
                    "1",
                    "--memory",
                    "512m",
                    "--pids-limit",
                    "128",
                    "--cap-drop",
                    "ALL",
                    "--security-opt",
                    "no-new-privileges",
                    "--log-driver",
                    "none",
                    "--workdir",
                    workdir,
                    "--user",
                    user,
                    "--env",
                    "PYTHONDONTWRITEBYTECODE=1",
                    "--",
                    image,
                    *command,
                ]
            )
            control(["cp", "--archive", str(workspace), f"{name}:/workspace/"])
            if trusted_suite is not None:
                # Tar headers assign root ownership. On current engines --archive
                # applies Config.User instead, so omit it for this protected copy.
                with tempfile.TemporaryFile() as archive_file:
                    with tarfile.open(fileobj=archive_file, mode="w") as archive:
                        for path in [trusted_suite, *sorted(trusted_suite.rglob("*"))]:
                            relative = path.relative_to(trusted_suite).as_posix()
                            name_in_archive = "patchtrials-evaluator" + (
                                "/" + relative if relative != "." else ""
                            )
                            info = archive.gettarinfo(str(path), arcname=name_in_archive)
                            info.uid = info.gid = 0
                            info.uname = info.gname = "root"
                            info.mode = 0o755 if path.is_dir() else 0o644
                            if path.is_file():
                                with path.open("rb") as source:
                                    archive.addfile(info, source)
                            else:
                                archive.addfile(info)
                    archive_file.seek(0)
                    control(["cp", "-", f"{name}:/"], stdin=archive_file)
            try:
                subprocess.run(
                    [docker, "start", "--attach", name],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=timeout,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                status = "timed_out"
            else:
                state = json.loads(control(["inspect", "--format", "{{json .State}}", name]))
                if state.get("Status") != "exited" or state.get("Error"):
                    raise RuntimeError(f"Container did not exit normally: {state}")
                exit_code = state["ExitCode"]
                status = "completed"
        except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as exception:
            error = str(exception)
        finally:
            try:
                cleanup = subprocess.run(
                    [docker, "rm", "--force", name],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=30,
                    check=False,
                )
                if cleanup.returncode and "No such container" not in cleanup.stderr:
                    cleanup_error = cleanup.stderr.strip() or cleanup.stdout.strip()
            except (OSError, subprocess.TimeoutExpired) as exception:
                cleanup_error = str(exception)
        log.seek(0)
        output = log.read(OUTPUT_LIMIT + 1)
    return {
        "container_name": name,
        "image": image,
        "user": user,
        "workdir": workdir,
        "command": command,
        "protected_suite": trusted_suite is not None,
        "status": status,
        "exit_code": exit_code,
        "output": output[:OUTPUT_LIMIT].decode("utf-8", errors="replace"),
        "output_truncated": len(output) > OUTPUT_LIMIT,
        "error": error,
        "cleanup_error": cleanup_error,
        "duration_seconds": round(time.monotonic() - started, 3),
    }


def execution_trace(result: dict) -> dict:
    return {
        "format": FORMAT,
        "run_id": result["container_name"],
        "issue": "Run an explicit command in a copied container workspace",
        "execution": "container_command",
        "outcome": "not_evaluated",
        "cost_usd": 0,
        "duration_seconds": result["duration_seconds"],
        "events": [
            {
                "agent": "executor",
                "kind": "command",
                "message": f"{result['status']} · exit {result['exit_code']}",
                "artifact": json.dumps(result, indent=2),
            }
        ],
        "execution_result": result,
    }
