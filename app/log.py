"""Append-only audit log with a hash chain.

Every entry stores the hash of the previous entry and a hash of itself, so the
log can prove it has not been edited: change one character in the middle and
every hash after it stops matching. This is the same shape as a blockchain,
minus the consensus, and it is the cheapest honest answer to "how do you know
nobody edited the audit trail?".
"""
import hashlib
import json
import secrets
from datetime import datetime, timezone

from .db import connect

GENESIS_HASH = "0" * 64


def _canonical(payload):
    """One byte sequence per event, whatever the JSON key order was."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _hash(payload):
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()


def _event_hash(seq, event_id, recorded_at, actor, action, target, metadata, prev_hash):
    return _hash(
        {
            "seq": seq,
            "event_id": event_id,
            "recorded_at": recorded_at,
            "actor": actor,
            "action": action,
            "target": target,
            "metadata": metadata,
            "prev_hash": prev_hash,
        }
    )


def _row_to_dict(row):
    if row is None:
        return None
    event = dict(row)
    event["metadata"] = json.loads(event["metadata"])
    return event


def append(actor, action, target, metadata=None, path=None):
    """Append one event. The seq + prev_hash read happens under a write lock."""
    metadata = metadata or {}
    conn = connect(path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        last = conn.execute("SELECT seq, hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        seq = (last["seq"] + 1) if last else 1
        prev_hash = last["hash"] if last else GENESIS_HASH
        event_id = "evt_" + secrets.token_hex(8)
        recorded_at = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        digest = _event_hash(
            seq, event_id, recorded_at, actor, action, target, metadata, prev_hash
        )
        conn.execute(
            """INSERT INTO events (seq, event_id, recorded_at, actor, action, target,
                                   metadata, prev_hash, hash)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                seq,
                event_id,
                recorded_at,
                actor,
                action,
                target,
                json.dumps(metadata, sort_keys=True),
                prev_hash,
                digest,
            ),
        )
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()
    return get(seq, path=path)


def get(seq, path=None):
    conn = connect(path)
    try:
        row = conn.execute("SELECT * FROM events WHERE seq = ?", (seq,)).fetchone()
        return _row_to_dict(row)
    finally:
        conn.close()


def list_events(after=0, limit=50, actor=None, action=None, path=None):
    conn = connect(path)
    try:
        sql = "SELECT * FROM events WHERE seq > ?"
        params = [after]
        if actor:
            sql += " AND actor = ?"
            params.append(actor)
        if action:
            sql += " AND action = ?"
            params.append(action)
        sql += " ORDER BY seq ASC LIMIT ?"
        params.append(limit)
        rows = conn.execute(sql, params).fetchall()
        return [_row_to_dict(row) for row in rows]
    finally:
        conn.close()


def verify(path=None):
    """Recompute the whole chain and report the first entry that does not fit."""
    conn = connect(path)
    try:
        rows = conn.execute("SELECT * FROM events ORDER BY seq ASC").fetchall()
    finally:
        conn.close()

    previous = GENESIS_HASH
    for expected_seq, row in enumerate(rows, start=1):
        if row["seq"] != expected_seq:
            return {
                "ok": False,
                "checked": expected_seq - 1,
                "first_bad_seq": row["seq"],
                "reason": f"sequence gap: expected {expected_seq}, found {row['seq']}",
            }
        if row["prev_hash"] != previous:
            return {
                "ok": False,
                "checked": expected_seq - 1,
                "first_bad_seq": row["seq"],
                "reason": "previous hash does not match the entry before it",
            }
        recomputed = _event_hash(
            row["seq"],
            row["event_id"],
            row["recorded_at"],
            row["actor"],
            row["action"],
            row["target"],
            json.loads(row["metadata"]),
            row["prev_hash"],
        )
        if recomputed != row["hash"]:
            return {
                "ok": False,
                "checked": expected_seq - 1,
                "first_bad_seq": row["seq"],
                "reason": "stored hash does not match the entry's content",
            }
        previous = row["hash"]

    return {"ok": True, "checked": len(rows), "first_bad_seq": None, "head": previous}


def head(path=None):
    conn = connect(path)
    try:
        row = conn.execute("SELECT seq, hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        if row is None:
            return {"seq": 0, "hash": GENESIS_HASH}
        return {"seq": row["seq"], "hash": row["hash"]}
    finally:
        conn.close()
