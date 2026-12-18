import logging
from typing import Any, Dict, Optional
from fastapi import Header, HTTPException
from app.core.database import get_supabase_admin_client

logger = logging.getLogger(__name__)

SUPER_ADMIN_EMAIL = "makeromusa17@gmail.com"


def extract_bearer_token(authorization: Optional[str]) -> Optional[str]:
    """Extract the JWT token from an Authorization Bearer header."""
    if not authorization or not authorization.startswith("Bearer "):
        return None
    token = authorization.split("Bearer ", 1)[1].strip()
    return token or None


def get_user_from_header(authorization: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Verify Supabase JWT and ensure a matching row exists in the profiles table."""
    token = extract_bearer_token(authorization)
    if not token:
        return None
    try:
        client = get_supabase_admin_client()
        user_res = client.auth.get_user(token)
        if user_res and getattr(user_res, "user", None):
            user_id = str(user_res.user.id)
            user_email = user_res.user.email or "student@uon.ac.ke"
            metadata = user_res.user.user_metadata or {}
            full_name = metadata.get("full_name") or user_email.split("@")[0]

            try:
                prof = client.table("profiles").select("id").eq("id", user_id).execute()
                if not prof.data:
                    client.table("profiles").insert({
                        "id": user_id,
                        "email": user_email,
                        "full_name": full_name,
                    }).execute()
                    logger.info(f"Created profile record for authenticated student: {user_email} ({user_id})")
            except Exception as pe:
                logger.warning(f"Could not auto-create profile for {user_email}: {pe}")

            return {
                "id": user_id,
                "email": user_email,
                "metadata": metadata,
            }
    except Exception as exc:
        logger.debug(f"Auth token verification skipped or failed: {exc}")
    return None


def require_user(authorization: Optional[str] = Header(None)) -> Dict[str, Any]:
    """FastAPI dependency that requires a valid authenticated user or raises HTTP 401."""
    user = get_user_from_header(authorization)
    if not user:
        raise HTTPException(
            status_code=401,
            detail="Authentication required. Please sign in to continue.",
        )
    return user
