import sqlite3
import threading

from app import log
from app.db import connect


def test_first_event_links_to_genesis(db):
    event = log.append("sara", "invoice.create", "invoice:1")
    assert event["seq"] == 1
    assert event["prev_hash"] == log.GENESIS_HASH
    assert len(event["hash"]) == 64


def test_each_event_links_to_the_one_before(db):
    first = log.append("sara", "invoice.create", "invoice:1")
    second = log.append("omar", "invoice.send", "invoice:1")
    third = log.append("sara", "invoice.pay", "invoice:1")

    assert second["prev_hash"] == first["hash"]
    assert third["prev_hash"] == second["hash"]
    assert log.verify()["ok"] is True
    assert log.verify()["checked"] == 3


def test_empty_log_verifies(db):
    result = log.verify()
    assert result["ok"] is True
    assert result["checked"] == 0
    assert result["head"] == log.GENESIS_HASH


def test_metadata_does_not_depend_on_key_order(db):
    first = log.append("sara", "user.update", "user:7", {"a": 1, "b": 2})
    second = log.append("sara", "user.update", "user:7", {"b": 2, "a": 1})
    assert first["metadata"] == second["metadata"]
    assert log.verify()["ok"] is True


def test_editing_an_entry_breaks_verification(db):
    log.append("sara", "invoice.create", "invoice:1")
    log.append("omar", "invoice.send", "invoice:1")
    log.append("sara", "invoice.pay", "invoice:1")

    conn = connect()
    try:
        conn.execute("UPDATE events SET target = 'invoice:999' WHERE seq = 2")
    finally:
        conn.close()

    result = log.verify()
    assert result["ok"] is False
    assert result["first_bad_seq"] == 2
    assert "does not match" in result["reason"]


def test_deleting_an_entry_is_caught(db):
    log.append("sara", "invoice.create", "invoice:1")
    log.append("omar", "invoice.send", "invoice:1")
    log.append("sara", "invoice.pay", "invoice:1")

    conn = connect()
    try:
        conn.execute("DELETE FROM events WHERE seq = 2")
    finally:
        conn.close()

    result = log.verify()
    assert result["ok"] is False
    assert result["first_bad_seq"] == 3
    assert "sequence gap" in result["reason"]


def test_reordering_is_caught(db):
    log.append("sara", "a", "x")
    log.append("omar", "b", "y")

    conn = connect()
    try:
        conn.execute("UPDATE events SET seq = 99 WHERE seq = 1")
    finally:
        conn.close()

    assert log.verify()["ok"] is False


def test_cursor_pagination_walks_the_log(db):
    for index in range(7):
        log.append("sara", "tick", f"job:{index}")

    page = log.list_events(after=0, limit=3)
    assert [event["seq"] for event in page] == [1, 2, 3]
    page = log.list_events(after=3, limit=3)
    assert [event["seq"] for event in page] == [4, 5, 6]
    page = log.list_events(after=6, limit=3)
    assert [event["seq"] for event in page] == [7]


def test_filtering_by_actor(db):
    log.append("sara", "a", "x")
    log.append("omar", "b", "y")
    assert [e["actor"] for e in log.list_events(actor="omar")] == ["omar"]


def test_parallel_appends_keep_one_chain(db):
    def worker(index):
        log.append("bot", "tick", f"job:{index}")

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(25)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    result = log.verify()
    assert result["ok"] is True
    assert result["checked"] == 25

    conn = connect()
    try:
        seqs = [row["seq"] for row in conn.execute("SELECT seq FROM events ORDER BY seq").fetchall()]
    finally:
        conn.close()
    assert seqs == list(range(1, 26))
