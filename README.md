# Audit log service

An append-only audit log that can prove it has not been edited. Each entry
stores the hash of the entry before it and a hash of itself, so changing one
character in the middle invalidates every hash after it.

```
POST /events   {"actor":"sara","action":"invoice.pay","target":"invoice:1"}  -> 201, seq 3
GET  /events?after=2&limit=50                                                 -> page + next cursor
GET  /verify                                                                  -> {"ok": true, "checked": 3}
```

There is no update route and no delete route. That is the design.

## The hash chain

```
seq 1  prev=000...000  hash=sha256(seq,id,ts,actor,action,target,metadata,prev)
seq 2  prev=<hash 1>   hash=sha256(seq,id,ts,actor,action,target,metadata,prev)
seq 3  prev=<hash 2>   hash=sha256(...)
```

`/verify` walks the table in order and recomputes every hash from the stored
fields. It reports the first entry that does not fit, with one of three reasons:

- a stored hash no longer matches the entry's content (somebody edited a field);
- the previous hash does not match the entry before it (somebody inserted or
  swapped rows);
- a gap in the sequence (somebody deleted a row).

Each event's fields are serialised canonically before hashing - sorted keys, no
whitespace - so `{"a":1,"b":2}` and `{"b":2,"a":1}` produce the same hash and the
verification never fails for a cosmetic reason.

## What this proves, and what it does not

It proves the log is internally consistent: nobody changed a stored row through
the service, and no row was quietly dropped. It does **not** stop somebody with
write access to the database from rewriting the whole chain from the edited point
onwards. The standard defence is to publish the head hash somewhere the operator
cannot rewrite - another system, a daily email, a public checkpoint - and compare
it later. `GET /health` returns the current head hash for exactly that.

## Concurrency

Appending reads the last hash and writes the next row, so two appends at the same
moment could both claim the same `prev_hash`. Both happen inside one
`BEGIN IMMEDIATE` transaction, so appends are serialised and the chain stays
linear. `test_parallel_appends_keep_one_chain` runs 25 threads and checks the
result is a clean 1..25 chain.

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | status plus the current head `{seq, hash}` |
| POST | `/events` | append `{actor, action, target, metadata}` |
| GET | `/events?after=&limit=&actor=&action=` | cursor pagination, oldest first |
| GET | `/events/{seq}` | one entry |
| GET | `/verify` | recompute the chain |

Pagination is a cursor (`after=seq`), not an offset: an offset shifts when rows
are appended while a client is paging, and this log is append-heavy by nature.

## Running it

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

SQLite file `audit.sqlite3`, override with `AUDIT_DB`. Docs at
<http://127.0.0.1:8000/docs>. `scripts/verify_api.sh` appends three events,
verifies, edits a row with `sqlite3` behind the service's back, and verifies
again to show the failure.

## Tests

```bash
pytest
```

16 tests:

- the chain: genesis link, each entry pointing at the one before, an empty log
  verifying, metadata hashing independent of key order;
- tamper evidence: an edited field, a deleted row and a reordered row each caught
  at the right `seq` with the right reason;
- concurrency: 25 parallel appends produce a clean 1..25 chain;
- the HTTP layer: record and read back, cursor pagination, `/verify` on a clean
  chain, 404 for an unknown entry, no PUT or DELETE route, and field validation.

## Tradeoffs

The whole chain is verified in one pass, which is fine for tens of thousands of
entries and not for millions; the next step is periodic signed checkpoints so
verification can start from a known-good point instead of genesis. Entries are
stored as JSON text, so the log is readable with `sqlite3` and grep, at the cost
of a little space.

## Layout

```
app/db.py        schema and connections
app/log.py       append, list, verify, head - the chain lives here
app/main.py      HTTP routes (no mutation routes on purpose)
tests/           chain tests, tamper tests, race test, API tests
scripts/         curl + sqlite3 walkthrough
```

## بالعربي

سجل تدقيق (audit log) بـ FastAPI، الإضافة بس: مفيش تعديل ومفيش حذف. كل صف بيخزّن هاش الصف اللي قبله وهاش نفسه، فأي تغيير في النص بيكسر كل الهاشات اللي بعده.

`/verify` بيمشي على الجدول بالترتيب ويعيد حساب كل هاش، ولو لقى صف مش مظبوط بيرجّع رقمه وسبب المشكلة: محتوى متغيّر، أو رابط مقطوع، أو رقم ناقص من التسلسل.

ده بيثبت إن السجل متسق داخليًا، لكنه مش بيمنع حد عنده وصول لقاعدة البيانات إنه يعيد كتابة السلسلة من نقطة معينة. الحل المعتاد إنك تنشر الهاش الأخير في مكان تاني (سيستم تاني أو إيميل يومي) وتقارن بعدين، عشان كده `/health` بيرجّع الهاش الحالي.

التشغيل:

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

الاختبارات بـ `pytest` (16 اختبار، منهم اختبار 25 إضافة متوازية بتطلع سلسلة سليمة من 1 لـ 25).
