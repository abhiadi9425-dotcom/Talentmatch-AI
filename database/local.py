"""Manage the private, project-local PostgreSQL development cluster."""

import argparse
import shlex
import subprocess
from pathlib import Path

import embedded_postgres
from sqlalchemy.engine import URL

root = Path(__file__).resolve().parents[1] / ".postgres"
data = root / "data"
bin_dir = Path(embedded_postgres.__file__).parent / "pginstall" / "bin"
database = "talentmatch"


def run(tool: str, *args: str, check: bool = True) -> int:
    return subprocess.run([bin_dir / tool, *args], check=check).returncode


def start() -> None:
    root.mkdir(mode=0o700, exist_ok=True)
    if root.is_symlink() or root.stat().st_mode & 0o077:
        raise SystemExit(f"{root} must be a private directory with mode 0700")
    if not (data / "PG_VERSION").exists():
        run(
            "initdb", "-D", str(data), "--username", database, "--auth-local", "trust",
            "--auth-host", "reject", "--no-locale", "--encoding", "UTF8",
        )
    if run("pg_ctl", "-D", str(data), "status", check=False) != 0:
        options = shlex.join(["-c", "listen_addresses=", "-k", str(root)])
        run("pg_ctl", "-D", str(data), "-l", str(root / "postgres.log"), "-o", options, "-w", "start")

    # Use PostgreSQL's existing maintenance database to create the app database once.
    command = [
        bin_dir / "psql", "-X", "-h", str(root), "-U", database, "-d", "postgres",
        "-Atc", "SELECT 1 FROM pg_database WHERE datname = 'talentmatch'",
    ]
    if subprocess.check_output(command, text=True).strip() != "1":
        run("createdb", "-h", str(root), "-U", database, database)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["start", "stop", "url"])
    action = parser.parse_args().action
    if action == "start":
        start()
    elif action == "stop":
        run("pg_ctl", "-D", str(data), "-m", "fast", "-w", "stop")
    else:
        print(URL.create("postgresql+psycopg", username=database, database=database, query={"host": str(root)}))


if __name__ == "__main__":
    main()
