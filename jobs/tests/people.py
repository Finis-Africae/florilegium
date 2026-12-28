"""Acting as a person through the public functions, the way the page and the app do."""

import hashlib
import json
from contextlib import contextmanager
from uuid import uuid4

import psycopg
import pytest


def invite(conn, code, uses=20, days=1):
    conn.execute("insert into local.invites (code_hash, expires_at, uses_left) values (%s, now() + make_interval(days => %s), %s)",
                 (hashlib.sha256(code.encode()).digest(), days, uses))
    conn.commit()


@contextmanager
def signed_in(conn, user, role="authenticated"):
    """What Supabase's API does for each request: switch role and say who is calling."""
    with conn.transaction():
        conn.execute("select set_config('request.jwt.claims', %s, true)", (json.dumps({"sub": str(user)} if user else {}),))
        conn.execute(f"set local role {role}")
        yield lambda q, *a: conn.execute(q, a).fetchall()
        conn.execute("reset role")


def refused(conn, user, query, *args, role="authenticated"):
    with pytest.raises(psycopg.Error) as e, signed_in(conn, user, role) as q:
        q(query, *args)
    return str(e.value)


def new_user(conn):
    user = uuid4()
    conn.execute("insert into auth.users (id) values (%s)", (user,))
    conn.commit()
    return user
