#!/usr/bin/env python3
"""Turn accounts on or off, so several people can share one DeepGlottt server.

With accounts on, everyone signs in and has their own words, reviews, plans, readings
and pet. The first account is the admin: it keeps the data the server already has (from
before accounts) and makes the other accounts from Admin › Users in the app; each
person then sets their own password the first time they sign in.

    python scripts/accounts.py status
    python scripts/accounts.py on --admin <name>   # asks for the admin's password
    python scripts/accounts.py off                 # everyone's data stays where it is

In Docker (the server's settings live in its data folder):

    docker exec -it -u deepglottt deepglottt python /app/scripts/accounts.py on --admin <name>
    docker restart deepglottt

The password can also come from DEEPGLOTTT_ADMIN_PASSWORD (for scripted installs).
A restart is needed after "on" or "off": the setting is read when the server starts.
"""

from __future__ import annotations

import argparse
import getpass
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

MIN_PASSWORD = 8
# Stay signed in for a month (the default is a day): Glotti on the Mac borrows the app's
# login, and nobody wants to sign in again every morning at home.
HOUSEHOLD_LOGIN_HOURS = 24 * 30


def _settings():
    from deepglottt.services.config.runtime_settings import get_runtime_settings_service

    return get_runtime_settings_service()


def _match_owner(*paths: Path) -> None:
    """Run as root (docker exec without -u): give the files back to the app's user."""
    if not hasattr(os, "geteuid") or os.geteuid() != 0:
        return
    for path in paths:
        if path.exists():
            owner = path.parent.stat()
            os.chown(path, owner.st_uid, owner.st_gid)


def _written() -> list[Path]:
    from deepglottt.multi_user import identity

    return [Path(_settings().path_for("auth")), identity.USERS_FILE.parent, identity.USERS_FILE]


def _users() -> dict:
    from deepglottt.multi_user.identity import load_users

    return load_users()


def status() -> int:
    on = bool(_settings().load_auth(include_process_overrides=False)["enabled"])
    users = _users()
    print(f"Accounts: {'on' if on else 'off'}")
    for name, record in users.items():
        print(f"  {name} ({record.get('role', 'user')})")
    if on and not users:
        print("  No accounts yet: the first person to open the app creates the admin account.")
    return 0


def _password() -> str:
    password = os.environ.get("DEEPGLOTTT_ADMIN_PASSWORD", "")
    if password:
        return password
    if not sys.stdin.isatty():
        sys.exit("Set DEEPGLOTTT_ADMIN_PASSWORD or run this in a terminal (docker exec -it …).")
    while True:
        first = getpass.getpass("Admin password: ")
        if len(first) < MIN_PASSWORD:
            print(f"At least {MIN_PASSWORD} characters, please.")
            continue
        if getpass.getpass("Again: ") == first:
            return first
        print("They didn't match, try again.")


def turn_on(admin: str | None) -> int:
    users = _users()
    if not users:
        if not admin:
            sys.exit(
                "There are no accounts yet: name the admin with --admin <name> "
                "(it keeps the data this server already has)."
            )
        password = _password()
        if len(password) < MIN_PASSWORD:
            sys.exit(f"The password needs at least {MIN_PASSWORD} characters.")
        from deepglottt.multi_user.identity import save_user
        from deepglottt.services.auth import hash_password

        record = save_user(admin.strip(), hash_password(password), role="admin")
        print(f"Admin account '{admin.strip()}' created ({record['role']}).")
    elif admin and admin not in users:
        print(f"Accounts already exist; '{admin}' was not created. Add people from Admin › Users.")
    service = _settings()
    current = service.load_auth(include_process_overrides=False)
    changes = {"enabled": True}
    if int(current.get("token_expire_hours") or 24) == 24:  # untouched default
        changes["token_expire_hours"] = HOUSEHOLD_LOGIN_HOURS
    service.save_auth({**current, **changes})
    _match_owner(*_written())
    print("Accounts are on. Restart DeepGlottt to apply (docker restart deepglottt).")
    return 0


def turn_off() -> int:
    service = _settings()
    current = service.load_auth(include_process_overrides=False)
    service.save_auth({**current, "enabled": False})
    _match_owner(*_written())
    print(
        "Accounts are off. Everyone now sees the admin's data; the others' data stays in "
        "data/users/ for when accounts are turned on again. Restart DeepGlottt to apply."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    on = sub.add_parser("on")
    on.add_argument("--admin", help="name of the admin account (needed the first time)")
    sub.add_parser("off")
    args = parser.parse_args(argv)
    if args.command == "status":
        return status()
    if args.command == "on":
        return turn_on(args.admin)
    return turn_off()


if __name__ == "__main__":
    raise SystemExit(main())
