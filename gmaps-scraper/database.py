import asyncio
from datetime import datetime, timezone
from pathlib import Path

import aiosqlite

DB_PATH = Path(__file__).parent / "scraper.db"

DDL = """
CREATE TABLE IF NOT EXISTS runs (
    id           TEXT PRIMARY KEY,
    query        TEXT NOT NULL,
    location     TEXT NOT NULL,
    max_results  INTEGER NOT NULL DEFAULT 20,
    status       TEXT NOT NULL DEFAULT 'queued',
    created_at   TEXT NOT NULL,
    started_at   TEXT,
    finished_at  TEXT,
    result_count INTEGER DEFAULT 0,
    error_msg    TEXT
);

CREATE TABLE IF NOT EXISTS results (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id          TEXT NOT NULL,
    name            TEXT,
    category        TEXT,
    address         TEXT,
    phone           TEXT,
    website         TEXT,
    rating          REAL,
    review_count    INTEGER,
    latitude        REAL,
    longitude       REAL,
    hours           TEXT,
    google_maps_url TEXT,
    -- Audit fields
    is_up           INTEGER DEFAULT 0,
    has_ssl         INTEGER DEFAULT 0,
    tech_stack      TEXT,
    seo_issues      TEXT,
    performance_score REAL,
    accessibility_score REAL,
    cls             REAL,
    tti             TEXT,
    working_url     TEXT,
    bad_map_url     INTEGER DEFAULT 0,
    email_draft     TEXT,
    owner_contact   TEXT,
    social_profiles TEXT,
    built_by_agency TEXT,
    pitchable_issues TEXT
);
CREATE INDEX IF NOT EXISTS idx_results_run_id ON results(run_id);

CREATE TABLE IF NOT EXISTS logs (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    ts     TEXT NOT NULL,
    msg    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_logs_run_id ON logs(run_id);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(DDL)
        await db.commit()


async def create_run(run_id: str, query: str, location: str, max_results: int) -> dict:
    row = {
        "id": run_id,
        "query": query,
        "location": location,
        "max_results": max_results,
        "status": "queued",
        "created_at": _now(),
        "started_at": None,
        "finished_at": None,
        "result_count": 0,
        "error_msg": None,
    }
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO runs (id,query,location,max_results,status,created_at) VALUES (?,?,?,?,?,?)",
            (run_id, query, location, max_results, "queued", row["created_at"]),
        )
        await db.commit()
    return row


async def update_run(run_id: str, **kwargs):
    if not kwargs:
        return
    cols = ", ".join(f"{k}=?" for k in kwargs)
    vals = list(kwargs.values()) + [run_id]
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(f"UPDATE runs SET {cols} WHERE id=?", vals)
        await db.commit()


async def get_runs() -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM runs ORDER BY created_at DESC") as cur:
            rows = await cur.fetchall()
    return [dict(r) for r in rows]


async def get_run(run_id: str) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM runs WHERE id=?", (run_id,)) as cur:
            row = await cur.fetchone()
    return dict(row) if row else None


async def insert_results(run_id: str, rows: list[dict]):
    cols = ("name","category","address","phone","website",
            "rating","review_count","latitude","longitude","hours","google_maps_url")
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executemany(
            f"INSERT INTO results (run_id,{','.join(cols)}) VALUES (?,{','.join('?'*len(cols))})",
            [(run_id, *(r.get(c) for c in cols)) for r in rows],
        )
        await db.commit()


async def get_results(run_id: str) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM results WHERE run_id=?", (run_id,)) as cur:
            rows = await cur.fetchall()
    return [dict(r) for r in rows]


async def update_result_audit(result_id: int, audit_data: dict):
    if not audit_data:
        return
    cols = ", ".join(f"{k}=?" for k in audit_data)
    vals = list(audit_data.values()) + [result_id]
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(f"UPDATE results SET {cols} WHERE id=?", vals)
        await db.commit()


async def append_log(run_id: str, msg: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO logs (run_id,ts,msg) VALUES (?,?,?)",
            (run_id, _now(), msg),
        )
        await db.commit()


async def get_logs(run_id: str) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT ts, msg FROM logs WHERE run_id=? ORDER BY id", (run_id,)
        ) as cur:
            rows = await cur.fetchall()
    return [dict(r) for r in rows]


if __name__ == "__main__":
    async def _test():
        await init_db()
        r = await create_run("test-1", "coffee", "Dhaka", 5)
        print("created:", r)
        await update_run("test-1", status="running", started_at=_now())
        await append_log("test-1", "Navigating...")
        await append_log("test-1", "Found 5 listings.")
        await insert_results("test-1", [
            {"name": "Cafe X", "rating": 4.5, "google_maps_url": "https://maps.google.com/..."}
        ])
        await update_run("test-1", status="done", result_count=1, finished_at=_now())
        print("runs:", await get_runs())
        print("results:", await get_results("test-1"))
        print("logs:", await get_logs("test-1"))

    asyncio.run(_test())
