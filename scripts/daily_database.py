"""Opt-in preflight for the user-local Windows PostgreSQL 17 installation."""

from pathlib import Path
import subprocess
import time


def ensure_local_server(config, log, *, home=None, run=subprocess.run, pause=time.sleep):
    """Start only a stopped, loopback-only installation. Leave live servers untouched."""
    if (config["ENGINE"] != "django.db.backends.postgresql"
            or config["HOST"] != "127.0.0.1" or str(config["PORT"]) != "5432"):
        raise RuntimeError("Unexpected local database endpoint")
    root = (home or Path.home()) / "PostgreSQL" / "17"
    data = root / "data"
    binary = root / "pgsql" / "bin"
    if (data / "PG_VERSION").read_text(encoding="ascii").strip() != "17":
        raise RuntimeError("Unexpected database version")

    def command(program, *args, timeout=15):
        return run([str(binary / (program + ".exe")), *args], capture_output=True,
                   text=True, errors="replace", timeout=timeout,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def ready():
        return command("pg_isready", "-h", "127.0.0.1", "-p", "5432", "-t", "5",
                       "-U", config["USER"], "-d", config["NAME"]).returncode

    cluster = ["-D", str(data)]
    status = command("pg_ctl", "status", *cluster).returncode
    listener = ready()
    if status == 0 and listener == 1:
        # Another process may already have initiated crash recovery.
        deadline = time.monotonic() + 1200
        while listener == 1 and time.monotonic() < deadline:
            pause(5)
            listener = ready()
        if listener == 0 and command("pg_ctl", "status", *cluster).returncode == 0:
            return "waited_for_recovery"
        raise RuntimeError("Existing PostgreSQL did not become ready")
    if status == 0 and listener == 0:
        return "already_running"
    if status != 3 or listener != 2:
        raise RuntimeError("Cannot confirm stopped local cluster and free endpoint")
    for key, allowed in (("port", {"5432"}), ("listen_addresses", {"localhost", "127.0.0.1"})):
        result = command("postgres", *cluster, "-C", key)
        if result.returncode or result.stdout.strip() not in allowed:
            raise RuntimeError("Unexpected PostgreSQL listener configuration")
    # Allow a cold startup to finish its normal filesystem sync and WAL replay.
    # Never remove a PID file, reset WAL or initialize a new cluster.
    start = command("pg_ctl", "start", *cluster, "-l", str(log), "-w", "-t", "1200", timeout=1230)
    if start.returncode or ready() != 0:
        raise RuntimeError("Local PostgreSQL startup did not complete")
    return "started"
