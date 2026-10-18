"""Set the shop passcode — run on the shop PC itself.

    python -m rxpharma.tools.access_cli

Needed only when the backend is opened to the shop network (a second station, or a
phone used as the strip camera). The passcode is typed here, hashed, and never
travels; without one, off-machine requests are refused outright.
"""
from __future__ import annotations

import getpass
import os
import sys
from datetime import datetime, timezone

from ..kernel.access import is_configured, set_passcode
from ..kernel.db import Database


def main() -> int:
    db = Database(os.environ.get("RXPHARMA_DB", "sqlite:///rxpharma.db"))
    db.create_all()
    if is_configured(db):
        print("A passcode is already set. Continuing will replace it.")
    first = getpass.getpass("New shop passcode (min 6 characters): ")
    again = getpass.getpass("Type it again: ")
    if first != again:
        print("Those did not match. Nothing changed.")
        return 1
    try:
        set_passcode(db, first, at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    except ValueError as err:
        print(f"{err}. Nothing changed.")
        return 1
    print("Passcode set. Stations on the shop network must now sign in with it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
