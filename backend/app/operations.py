"""Operational entry points; never print DSNs, keys or raw driver errors."""

import argparse
import asyncio
import sys

from app.core.config import get_settings
from app.infrastructure.operations.migrations import migrate_database


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["migrate"])
    parser.parse_args()
    try:
        asyncio.run(migrate_database(get_settings().database_url))
    except Exception as error:
        print(f"migration_failed ({type(error).__name__}); no se inicia la aplicacion.", file=sys.stderr)
        return 1
    print("migration_ready", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
