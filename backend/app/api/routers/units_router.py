import logging
from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException
from app.core.auth import SUPER_ADMIN_EMAIL, get_user_from_header, require_user
from app.core.database import get_supabase_admin_client

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/health")
def health_check():
    return {"status": "healthy", "service": "EduRAG Scholar Backend"}


@router.get("/units")
def get_units(authorization: Optional[str] = Header(None)):
    """Return active system units plus private units created by the authenticated user."""
    user = get_user_from_header(authorization)
    client = get_supabase_admin_client()
    res = client.table("units").select("*").eq("status", "active").order("code").execute()
    all_units = res.data or []

    user_id = user.get("id") if user else None
    filtered = [
        u for u in all_units
        if u.get("is_system_unit", True) or (user_id and u.get("created_by") == user_id)
    ]
    return {"units": filtered}


@router.post("/units")
async def create_unit(body: dict, authorization: Optional[str] = Header(None)):
    """Create a new course unit (active immediately for admins, pending approval for students)."""
    user = get_user_from_header(authorization)
    code = (body.get("code") or "").strip().upper()
    name = (body.get("name") or "").strip()
    if not code or not name:
        raise HTTPException(status_code=400, detail="Unit code and name are required.")
    supabase = get_supabase_admin_client()
    try:
        existing = supabase.table("units").select("code,name,lecturer,venue").eq("code", code).execute()
        if existing.data:
            return {"unit": existing.data[0], "created": False}

        is_admin_user = False
        if user:
            if user.get("email") == SUPER_ADMIN_EMAIL:
                is_admin_user = True
            else:
                p_check = supabase.table("profiles").select("is_admin").eq("id", user["id"]).maybe_single().execute()
                is_admin_user = (p_check.data or {}).get("is_admin", False)

        row = {
            "code": code,
            "name": name,
            "lecturer": body.get("lecturer") or "Faculty Lecturer",
            "venue": body.get("venue") or "Main Campus",
            "is_system_unit": body.get("is_system_unit", is_admin_user),
            "status": "active" if is_admin_user else "pending_approval",
            "created_by": user["id"] if user else None,
        }
        resp = supabase.table("units").insert(row).execute()
        return {"unit": resp.data[0] if resp.data else row, "created": True}
    except Exception as e:
        logger.error(f"Create unit error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/units/request")
async def request_custom_unit(body: dict, user: dict = Depends(require_user)):
    """Allow an authenticated student to request a custom unit pending admin approval."""
    code = (body.get("code") or "").strip().upper()
    name = (body.get("name") or "").strip()
    if not code or not name:
        raise HTTPException(status_code=400, detail="Unit code and name are required.")
    supabase = get_supabase_admin_client()
    try:
        existing = supabase.table("units").select("code,name,status,created_by").eq("code", code).execute()
        if existing.data:
            return {"unit": existing.data[0], "created": False, "message": "Unit code already exists."}
        row = {
            "code": code,
            "name": name,
            "lecturer": body.get("lecturer") or "Faculty Lecturer",
            "venue": body.get("venue") or "Main Campus",
            "is_system_unit": False,
            "status": "pending_approval",
            "created_by": user["id"],
        }
        resp = supabase.table("units").insert(row).execute()
        return {
            "unit": resp.data[0] if resp.data else row,
            "created": True,
            "message": "Unit request submitted! It will appear in your workspace once approved by Admin.",
        }
    except Exception as e:
        logger.error(f"Request custom unit error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/profiles/me")
async def get_my_profile(user: dict = Depends(require_user)):
    """Return the authenticated user's profile including is_admin and enrolled_units."""
    supabase = get_supabase_admin_client()
    try:
        result = supabase.table("profiles").select("*").eq("id", user["id"]).maybe_single().execute()
        profile = result.data or {}
        if user["email"] == SUPER_ADMIN_EMAIL:
            profile["is_admin"] = True
        return {
            "id": user["id"],
            "email": user["email"],
            "full_name": profile.get("full_name") or user.get("metadata", {}).get("full_name") or "",
            "is_admin": profile.get("is_admin", False),
            "enrolled_units": profile.get("enrolled_units") or [],
        }
    except Exception as e:
        logger.error(f"Get profile error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/profiles/enroll")
async def enroll_units(body: dict, user: dict = Depends(require_user)):
    """Save the student's enrolled unit codes."""
    unit_codes = body.get("unit_codes") or []
    if not isinstance(unit_codes, list):
        raise HTTPException(status_code=400, detail="unit_codes must be a list.")
    supabase = get_supabase_admin_client()
    try:
        codes = list(set(c.strip().upper() for c in unit_codes if c.strip()))[:8]
        supabase.table("profiles").update({"enrolled_units": codes}).eq("id", user["id"]).execute()
        return {"success": True, "enrolled_units": codes}
    except Exception as e:
        logger.error(f"Enroll units error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/timetable")
def get_timetable():
    """Return weekly teaching timetable slots."""
    client = get_supabase_admin_client()
    res = (
        client.table("timetable_slots")
        .select("*, units(name, lecturer)")
        .order("day_of_week")
        .order("start_time")
        .execute()
    )
    return {"timetable": res.data or []}
