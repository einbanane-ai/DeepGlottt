from __future__ import annotations

from contextlib import closing
import sqlite3

import pytest

from deepglottt.services.session import get_sqlite_session_store
from deepglottt.services.workspace.context import workspace_context
from deepglottt.services.workspace.data_migration import migrate_data
from deepglottt.services.workspace.session_transfer import _conflicts
from tests.services.workspace.test_data_scope import account as account


def test_conflict_check_quotes_legacy_unique_column_names():
    with closing(sqlite3.connect(":memory:")) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("ATTACH DATABASE ':memory:' AS target")
        conn.execute('CREATE TABLE main.sessions (id TEXT PRIMARY KEY, "legacy""key" TEXT)')
        conn.execute(
            'CREATE TABLE target.sessions (id TEXT PRIMARY KEY, "legacy""key" TEXT UNIQUE)'
        )
        conn.execute("INSERT INTO main.sessions VALUES (?, ?)", ("moving", "shared"))
        conn.execute("INSERT INTO target.sessions VALUES (?, ?)", ("existing", "shared"))
        conn.execute("CREATE TEMP TABLE selected_sessions (id TEXT PRIMARY KEY)")
        conn.execute("INSERT INTO selected_sessions VALUES (?)", ("moving",))

        assert _conflicts(conn, "SELECT id FROM selected_sessions") == [
            "Destination conflict in sessions: legacy\"key='shared'."
        ]
