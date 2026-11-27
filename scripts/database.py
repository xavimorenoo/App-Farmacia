"""Binary-safe PostgreSQL backups and restore checks, never in-place restores."""

import argparse
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]


def database_name(value):
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", value):
        raise ValueError("Nombre de base de datos no valido.")
    return value


def backup_path(value):
    path = Path(value).expanduser().resolve()
    if path.is_relative_to(ROOT) or path.suffix != ".dump" or not path.parent.is_dir():
        raise ValueError("Usa un archivo .dump en una carpeta existente, privada y fuera del repositorio.")
    return path


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


class DatabaseTools:
    def __init__(self, compose=None, project="app-medica", env=None):
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,62}", project):
            raise ValueError("Proyecto Docker no valido.")
        self.compose = Path(compose or ROOT / "docker-compose.yml").resolve()
        self.project, self.env = project, env or os.environ.copy()

    def execute(self, *arguments, input_file=None, output_file=None):
        command = [
            "docker",
            "compose",
            "-f",
            str(self.compose),
            "-p",
            self.project,
            "exec",
            "-T",
            "postgres",
            *arguments,
        ]
        result = subprocess.run(
            command,
            cwd=ROOT,
            env=self.env,
            stdin=input_file,
            stdout=output_file or subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=600,
        )
        if result.returncode:
            raise RuntimeError(
                "Operacion PostgreSQL fallida. No se imprime stderr porque puede contener datos privados."
            )
        return result.stdout.decode("utf-8", errors="replace").strip() if output_file is None else None

    def sql(self, database, statement):
        database_name(database)
        return self.execute(
            "sh",
            "-c",
            'exec psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$1" -tA -c "$2"',
            "database-operation",
            database,
            statement,
        )

    def backup(self, output, source=None):
        output = backup_path(output)
        manifest = output.with_suffix(".dump.json")
        if output.exists() or manifest.exists():
            raise ValueError("No se sobrescriben copias ni manifiestos existentes.")
        if source:
            database_name(source)
        with output.open("xb") as stream:
            self.execute(
                "sh",
                "-c",
                'exec pg_dump -U "$POSTGRES_USER" -d "${1:-$POSTGRES_DB}" --format=custom --no-owner --no-privileges',
                "database-backup",
                source or "",
                output_file=stream,
            )
        # A checksum detects damage; it does not authenticate an untrusted backup.
        metadata = {
            "sha256": digest(output),
            "format": "postgresql-custom",
            "created_at": datetime.now(UTC).isoformat(),
        }
        with manifest.open("x", encoding="utf-8") as stream:
            json.dump(metadata, stream, indent=2)
        return output

    def restore_check(self, source, *, keep=False):
        source = backup_path(source)
        metadata = json.loads(source.with_suffix(".dump.json").read_text(encoding="utf-8"))
        if metadata.get("format") != "postgresql-custom" or metadata.get("sha256") != digest(source):
            raise ValueError("La copia y su manifiesto no coinciden. No se restaura.")
        name = "app_medica_restore_" + uuid4().hex
        self.sql("postgres", f'CREATE DATABASE "{name}"')
        successful = False
        try:
            with source.open("rb") as stream:
                self.execute(
                    "sh",
                    "-c",
                    'exec pg_restore -U "$POSTGRES_USER" -d "$1" --exit-on-error --single-transaction --no-owner --no-privileges',
                    "database-restore",
                    name,
                    input_file=stream,
                )
            revision = self.sql(name, "SELECT version_num FROM alembic_version")
            if not re.fullmatch(r"[0-9]{8}_[0-9]{4}", revision):
                raise ValueError("La copia no contiene una revision de App Medica reconocible.")
            self.sql(name, "SELECT count(*) FROM users; SELECT count(*) FROM treatments; SELECT count(*) FROM doses")
            successful = True
            return name, revision
        finally:
            if not (keep and successful):
                # The destination is always generated here, never app_medica or user input.
                self.sql("postgres", f'DROP DATABASE "{name}" WITH (FORCE)')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["backup", "restore-check"])
    parser.add_argument("--file", required=True)
    parser.add_argument("--acknowledge-sensitive-data", action="store_true")
    parser.add_argument("--trusted-backup", action="store_true")
    parser.add_argument("--keep-restored-database", action="store_true")
    args = parser.parse_args()
    if not args.acknowledge_sensitive_data or (args.command == "restore-check" and not args.trusted_backup):
        parser.error("Confirma los datos sensibles y, para restaurar, que la copia procede de una fuente de confianza.")
    try:
        tools = DatabaseTools()
        if args.command == "backup":
            tools.backup(args.file)
            print("Copia y manifiesto creados. Protegelos fuera de sincronizacion publica y del repositorio.")
        else:
            name, revision = tools.restore_check(args.file, keep=args.keep_restored_database)
            print(
                f"Restauracion verificada, revision {revision}. "
                + (f"Base conservada: {name}" if args.keep_restored_database else "Base temporal eliminada.")
            )
    except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired):
        print(
            "Operacion no completada. Revisa Docker, rutas, permisos e integridad; no se muestran datos ni errores SQL.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
