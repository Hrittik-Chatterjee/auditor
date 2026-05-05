import asyncio
import csv
import io
import json
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

import database as db
import jobs

STATIC_DIR = Path(__file__).parent / "static"
_DONE = "__done__"


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.init_db()
    yield


app = FastAPI(title="Maps Scraper", lifespan=lifespan)


# ── routes ────────────────────────────────────────────────────────────────────

@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


class RunRequest(BaseModel):
    query: str = Field(..., min_length=1)
    location: str = Field(..., min_length=1)
    max_results: int = Field(20, ge=1, le=200)


@app.post("/api/runs", status_code=201)
async def create_run(body: RunRequest):
    run_id = str(uuid.uuid4())
    run = await db.create_run(run_id, body.query, body.location, body.max_results)
    jobs.enqueue(run_id, body.query, body.location, body.max_results)
    return run


@app.get("/api/runs")
async def list_runs():
    return await db.get_runs()


@app.get("/api/runs/{run_id}")
async def get_run(run_id: str):
    run = await db.get_run(run_id)
    if not run:
        raise HTTPException(404, "Run not found")
    return run


@app.delete("/api/runs/{run_id}", status_code=204)
async def cancel_run(run_id: str):
    run = await db.get_run(run_id)
    if not run:
        raise HTTPException(404, "Run not found")
    await jobs.cancel_job(run_id)


@app.get("/api/runs/{run_id}/results")
async def run_results(run_id: str):
    run = await db.get_run(run_id)
    if not run:
        raise HTTPException(404, "Run not found")
    return await db.get_results(run_id)


@app.get("/api/runs/{run_id}/download/csv")
async def download_csv(run_id: str):
    run = await db.get_run(run_id)
    if not run:
        raise HTTPException(404, "Run not found")
    rows = await db.get_results(run_id)

    buf = io.StringIO()
    fields = [
        "name", "category", "address", "phone", "website", 
        "rating", "review_count", "hours", "tech_stack", 
        "is_up", "has_ssl", "seo_issues", "performance_score", 
        "accessibility_score", "cls", "tti", "email_draft",
        "owner_contact", "social_profiles", "built_by_agency",
        "pitchable_issues"
    ]
    writer = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)

    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="run-{run_id[:8]}.csv"'},
    )


@app.get("/api/runs/{run_id}/download/json")
async def download_json(run_id: str):
    run = await db.get_run(run_id)
    if not run:
        raise HTTPException(404, "Run not found")
    rows = await db.get_results(run_id)

    # Filter out fields that are not needed for the pitch
    unwanted_keys = {"id", "run_id", "latitude", "longitude", "google_maps_url", "working_url", "bad_map_url"}
    filtered_rows = [
        {k: v for k, v in row.items() if k not in unwanted_keys}
        for row in rows
    ]

    return StreamingResponse(
        iter([json.dumps(filtered_rows, indent=2, ensure_ascii=False)]),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="run-{run_id[:8]}.json"'},
    )


@app.get("/api/runs/{run_id}/stream")
async def stream_run(run_id: str, request: Request):
    run = await db.get_run(run_id)
    if not run:
        raise HTTPException(404, "Run not found")

    async def event_generator():
        # replay stored logs first
        for log in await db.get_logs(run_id):
            yield f"data: {log['msg']}\n\n"

        # if still active, stream live events
        current = await db.get_run(run_id)
        if current and current["status"] in ("queued", "running"):
            q = jobs.subscribe_sse(run_id)
            try:
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        msg = await asyncio.wait_for(q.get(), timeout=15)
                    except asyncio.TimeoutError:
                        yield "data: \n\n"  # heartbeat
                        continue
                    if msg == _DONE:
                        break
                    yield f"data: {msg}\n\n"
            finally:
                jobs.unsubscribe_sse(run_id, q)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


if __name__ == "__main__":
    uvicorn.run("server:app", host="0.0.0.0", port=8000, reload=False)
