from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request

from app.core.auth import require_user
from app.core.database import get_supabase_admin_client
from app.core.limiter import limiter
from app.workers.abstractor import run_nightly_abstraction_job, send_briefing_to_email

router = APIRouter()


@router.get("/briefings/today")
def get_today_briefing(user: dict = Depends(require_user)):
    """Fetch today's morning study briefing for authenticated users."""
    client = get_supabase_admin_client()
    res = client.table("daily_briefings").select("*").order("created_at", desc=True).limit(1).execute()
    if res.data:
        return {"briefing": res.data[0]}
    return {"briefing": None, "message": "No briefing generated yet today."}


@router.post("/briefings/trigger-now")
async def trigger_briefing_now(background_tasks: BackgroundTasks, user: dict = Depends(require_user)):
    """Trigger the scheduled briefing job in the background."""
    background_tasks.add_task(run_nightly_abstraction_job)
    return {"status": "accepted", "message": "Briefing job initiated in background."}


@router.post("/briefings/dispatch-to-me")
@limiter.limit("5/minute")
async def dispatch_briefing_to_scholar(request: Request, user: dict = Depends(require_user)):
    """Send today's study notes to the authenticated user's email."""
    if not user.get("email"):
        raise HTTPException(status_code=401, detail="Authentication required to receive personal email notes.")

    client = get_supabase_admin_client()
    try:
        prof_res = client.table("profiles").select("enrolled_units").eq("id", user["id"]).execute()
        enrolled_units = (prof_res.data[0].get("enrolled_units") if prof_res.data else []) or []
    except Exception:
        enrolled_units = []

    return await send_briefing_to_email(target_email=user["email"], unit_codes=enrolled_units)
