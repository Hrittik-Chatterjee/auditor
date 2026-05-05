import asyncio
from datetime import datetime, timezone

import database as db
from scraper import scrape

_task_registry: dict[str, asyncio.Task] = {}
_sse_queues: dict[str, list[asyncio.Queue]] = {}

_DONE = "__done__"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def subscribe_sse(run_id: str) -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue()
    _sse_queues.setdefault(run_id, []).append(q)
    return q


def unsubscribe_sse(run_id: str, q: asyncio.Queue):
    queues = _sse_queues.get(run_id, [])
    if q in queues:
        queues.remove(q)


async def _broadcast(run_id: str, msg: str):
    for q in list(_sse_queues.get(run_id, [])):
        await q.put(msg)


async def run_job(run_id: str, query: str, location: str, max_results: int):
    await db.update_run(run_id, status="running", started_at=_now())

    async def progress_callback(msg: str):
        await db.append_log(run_id, msg)
        await _broadcast(run_id, msg)

    try:
        results = await scrape(
            query, location, max_results,
            headless=False,
            progress_callback=progress_callback,
        )
        valid = [r for r in results if "error" not in r]
        await db.insert_results(run_id, valid)
        
        # --- Audit Phase ---
        from audit import run_full_audit
        from personalization import generate_email_draft, get_pitchable_issues
        
        inserted_results = await db.get_results(run_id)
        
        await progress_callback(f"  Starting audits for {len(inserted_results)} leads...")
        for row in inserted_results:
            website = row.get("website")
            if website:
                await progress_callback(f"  Auditing: {row.get('name', 'Unknown')} ({website})...")
                audit_data = await run_full_audit(website)
                
                if audit_data:
                    # Generate Email Draft based on audit
                    draft = generate_email_draft(row.get('name', ''), audit_data)
                    audit_data['email_draft'] = draft
                    audit_data['pitchable_issues'] = get_pitchable_issues(audit_data, True)
                    
                    # Update DB
                    await db.update_result_audit(row["id"], audit_data)
                
                await asyncio.sleep(1.5) # Prevent rate limiting
            else:
                audit_data = {'pitchable_issues': get_pitchable_issues({}, False)}
                await db.update_result_audit(row["id"], audit_data)
        # ------------------
        
        await db.update_run(
            run_id,
            status="done",
            result_count=len(valid),
            finished_at=_now(),
        )
        await progress_callback(f"  Done. Pipeline complete.")
    except asyncio.CancelledError:
        await db.update_run(run_id, status="cancelled", finished_at=_now())
        await _broadcast(run_id, "  Job cancelled.")
    except Exception as e:
        await db.update_run(run_id, status="error", error_msg=str(e), finished_at=_now())
        await progress_callback(f"  FATAL ERROR: {e}")
    finally:
        _task_registry.pop(run_id, None)
        await _broadcast(run_id, _DONE)


def enqueue(run_id: str, query: str, location: str, max_results: int):
    loop = asyncio.get_event_loop()
    task = loop.create_task(run_job(run_id, query, location, max_results))
    _task_registry[run_id] = task


async def cancel_job(run_id: str):
    task = _task_registry.get(run_id)
    if task and not task.done():
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    else:
        await db.update_run(run_id, status="cancelled", finished_at=_now())
