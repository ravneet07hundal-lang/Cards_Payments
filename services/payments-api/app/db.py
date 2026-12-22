"""PostgreSQL access. Only this service talks to the database."""

import os
import threading
from uuid import UUID

from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

SCHEMA = """
CREATE TABLE IF NOT EXISTS payments (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    idempotency_key text UNIQUE,
    merchant        text NOT NULL,
    card_brand      text NOT NULL,
    card_last4      char(4) NOT NULL,
    amount_minor    bigint NOT NULL CHECK (amount_minor > 0),
    currency        char(3) NOT NULL,
    status          text NOT NULL CHECK (status IN
                      ('PENDING', 'APPROVED', 'DECLINED', 'CAPTURED', 'REFUNDED')),
    response_code   char(2),
    response_text   text,
    auth_code       char(6),
    api_pod         text NOT NULL,
    authorizer_pod  text,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS payments_created_at_idx ON payments (created_at DESC);
"""

# Any fixed number works. It stops two pods creating the tables at the same moment.
SCHEMA_LOCK_ID = 720260

pool = ConnectionPool(
    make_conninfo(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME", "payments"),
        user=os.getenv("DB_USER", "payments"),
        password=os.getenv("DB_PASSWORD", ""),
        connect_timeout=3,
        client_encoding="UTF8",
    ),
    min_size=1,
    max_size=5,
    timeout=4,
    # Drops connections that died while the database pod was being replaced.
    check=ConnectionPool.check_connection,
    kwargs={"row_factory": dict_row},
    open=False,
)

_schema_ready = False
_schema_lock = threading.Lock()


def ensure_schema() -> None:
    """Create the tables once. Safe to call on every readiness check."""
    global _schema_ready
    if _schema_ready:
        return
    with _schema_lock, pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (SCHEMA_LOCK_ID,))
        conn.execute(SCHEMA)
        _schema_ready = True


def database_info() -> dict:
    with pool.connection() as conn:
        return conn.execute(
            """SELECT current_setting('server_version') AS version,
                      (SELECT count(*) FROM payments) AS payments"""
        ).fetchone()


def insert_pending(
    *, idempotency_key: str | None, merchant: str, brand: str, last4: str,
    amount_minor: int, currency: str, api_pod: str,
) -> tuple[dict, bool]:
    """Store the payment before asking for authorisation.

    Returns the row and whether it is new. A repeated idempotency key returns the
    first payment, so a retry can never charge twice.
    """
    with pool.connection() as conn:
        row = conn.execute(
            """INSERT INTO payments (idempotency_key, merchant, card_brand, card_last4,
                                     amount_minor, currency, status, api_pod)
               VALUES (%s, %s, %s, %s, %s, %s, 'PENDING', %s)
               ON CONFLICT (idempotency_key) DO NOTHING
               RETURNING *""",
            (idempotency_key, merchant, brand, last4, amount_minor, currency, api_pod),
        ).fetchone()
        if row:
            return row, True
        existing = conn.execute(
            "SELECT * FROM payments WHERE idempotency_key = %s", (idempotency_key,)
        ).fetchone()
        return existing, False


def record_decision(
    payment_id: UUID, *, approved: bool, code: str, text: str,
    auth_code: str | None, authorizer_pod: str | None,
) -> dict:
    with pool.connection() as conn:
        return conn.execute(
            """UPDATE payments
                  SET status = %s, response_code = %s, response_text = %s,
                      auth_code = %s, authorizer_pod = %s, updated_at = now()
                WHERE id = %s
            RETURNING *""",
            ("APPROVED" if approved else "DECLINED", code, text, auth_code,
             authorizer_pod, payment_id),
        ).fetchone()


def move_status(payment_id: UUID, *, expected: str, new: str) -> dict | None:
    """Change the status only if the payment is in the expected one."""
    with pool.connection() as conn:
        return conn.execute(
            """UPDATE payments SET status = %s, updated_at = now()
                WHERE id = %s AND status = %s
            RETURNING *""",
            (new, payment_id, expected),
        ).fetchone()


def get_payment(payment_id: UUID) -> dict | None:
    with pool.connection() as conn:
        return conn.execute("SELECT * FROM payments WHERE id = %s", (payment_id,)).fetchone()


def list_payments(limit: int) -> list[dict]:
    with pool.connection() as conn:
        return conn.execute(
            "SELECT * FROM payments ORDER BY created_at DESC LIMIT %s", (limit,)
        ).fetchall()
