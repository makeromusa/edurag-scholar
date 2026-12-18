import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from bson import ObjectId
from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.agents.rag_router import rag_router
from app.core.database import get_supabase_admin_client
from app.core.limiter import limiter
from app.core.mongodb import get_flashcards_collection
from app.services.spaced_repetition import calculate_sm2_review

logger = logging.getLogger(__name__)
router = APIRouter()

_memory_flashcards: dict = {}


class FlashcardGenerateRequest(BaseModel):
    unit_code: str
    topic: str
    card_count: Optional[int] = 5


class FlashcardReviewRequest(BaseModel):
    card_id: str
    quality: int


@router.post("/flashcards/generate")
@limiter.limit("15/minute")
async def generate_flashcards(request: Request, payload: FlashcardGenerateRequest):
    """Generate revision flashcards for a unit and persist them to MongoDB."""
    sys_inst = f"You are a university professor preparing flashcards for unit [{payload.unit_code}]."
    user_p = f"""Generate {payload.card_count} high-yield revision flashcards on the topic: '{payload.topic}'.
For each card, provide:
1. Question (clear, conceptual, or algorithmic)
2. Answer (concise, precise)
3. Lecturer Exam Trap / Pitfall

Format output strictly as a JSON array of objects:
[
  {{
    "question": "...",
    "answer": "...",
    "exam_trap": "..."
  }}
]
"""
    raw_response = await rag_router.generate_text(sys_inst, user_p)
    try:
        clean_json = raw_response.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        cards_data = json.loads(clean_json)
    except Exception:
        cards_data = [
            {"question": f"Key concept in {payload.topic}", "answer": str(raw_response)[:200], "exam_trap": "Review syllabus notes"}
        ]

    if isinstance(cards_data, dict):
        for k in ("cards", "flashcards", "data", "items"):
            if k in cards_data and isinstance(cards_data[k], list):
                cards_data = cards_data[k]
                break
        else:
            cards_data = [cards_data]
    if not isinstance(cards_data, list):
        cards_data = [
            {"question": f"Key concept in {payload.topic}", "answer": str(raw_response)[:200], "exam_trap": "Review syllabus notes"}
        ]

    inserted_cards = []
    col = None
    try:
        col = get_flashcards_collection()
    except Exception as me:
        logger.warning(f"Could not connect to MongoDB flashcards collection: {me}")
    now_iso = datetime.now(timezone.utc).isoformat()

    for idx, item in enumerate(cards_data):
        if not isinstance(item, dict):
            item = {"question": f"Question {idx + 1}", "answer": str(item), "exam_trap": "Review course notes"}
        card_id = str(uuid.uuid4())
        doc = {
            "_id": card_id,
            "unit_code": payload.unit_code,
            "topic": payload.topic,
            "question": item.get("question", f"Question {idx + 1}"),
            "answer": item.get("answer", "Refer to course notes."),
            "exam_trap": item.get("exam_trap", "Watch for key exam subtleties"),
            "repetitions": 0,
            "ease_factor": 2.5,
            "interval_days": 1,
            "next_review_at": now_iso,
            "created_at": now_iso,
        }
        _memory_flashcards[card_id] = doc

        if col is not None:
            try:
                res = await asyncio.wait_for(col.insert_one(dict(doc)), timeout=2.0)
                if res and res.inserted_id:
                    doc["_id"] = str(res.inserted_id)
                    _memory_flashcards[doc["_id"]] = doc
            except Exception as mongo_err:
                logger.warning(f"MongoDB flashcard insert warning: {mongo_err}")
        inserted_cards.append(doc)

    return {"status": "success", "cards": inserted_cards}


@router.get("/flashcards/due/{unit_code}")
async def get_due_flashcards(unit_code: str):
    """Retrieve due flashcards for a unit using SM-2 scheduling with in-memory fallback."""
    cards = []
    try:
        col = get_flashcards_collection()
        now_iso = datetime.now(timezone.utc).isoformat()
        docs = await asyncio.wait_for(
            col.find({"unit_code": unit_code, "next_review_at": {"$lte": now_iso}}).limit(10).to_list(length=10),
            timeout=1.5,
        )
        for doc in docs:
            doc["_id"] = str(doc["_id"])
            cards.append(doc)
            _memory_flashcards[doc["_id"]] = doc

        if not cards:
            docs_all = await asyncio.wait_for(
                col.find({"unit_code": unit_code}).limit(10).to_list(length=10),
                timeout=1.5,
            )
            for doc in docs_all:
                doc["_id"] = str(doc["_id"])
                cards.append(doc)
                _memory_flashcards[doc["_id"]] = doc
    except Exception as exc:
        logger.warning(f"MongoDB read failed for flashcards ({exc}), checking fallback store")

    if not cards:
        mem_cards = [c for c in _memory_flashcards.values() if c.get("unit_code", "").upper() == unit_code.upper()]
        cards.extend(mem_cards[:10])

    return {"unit_code": unit_code, "due_cards": cards, "count": len(cards)}


@router.post("/flashcards/review")
async def review_flashcard(payload: FlashcardReviewRequest):
    """Update card schedule from recall quality (0-5) using SM-2."""
    col = None
    try:
        col = get_flashcards_collection()
    except Exception:
        pass

    card = None
    if col is not None:
        try:
            card = await asyncio.wait_for(col.find_one({"_id": payload.card_id}), timeout=2.0)
            if not card and ObjectId.is_valid(payload.card_id):
                card = await asyncio.wait_for(col.find_one({"_id": ObjectId(payload.card_id)}), timeout=2.0)
        except Exception as exc:
            logger.warning(f"MongoDB find flashcard error: {exc}")

    if not card:
        card = _memory_flashcards.get(payload.card_id) or {
            "_id": payload.card_id,
            "repetitions": 0,
            "ease_factor": 2.5,
            "interval_days": 1,
            "topic": "Flashcard Study",
        }

    sm2_result = calculate_sm2_review(
        quality=payload.quality,
        repetitions=card.get("repetitions", 0),
        ease_factor=card.get("ease_factor", 2.5),
        previous_interval_days=card.get("interval_days", 1),
    )

    now_iso = datetime.now(timezone.utc).isoformat()
    card.update({
        "repetitions": sm2_result["repetitions"],
        "ease_factor": sm2_result["ease_factor"],
        "interval_days": sm2_result["interval_days"],
        "next_review_at": sm2_result["next_review_at"],
        "last_reviewed_at": now_iso,
    })
    _memory_flashcards[payload.card_id] = card

    if col is not None:
        try:
            update_query = (
                {"$or": [{"_id": payload.card_id}, {"_id": ObjectId(payload.card_id)}]}
                if ObjectId.is_valid(payload.card_id)
                else {"_id": payload.card_id}
            )
            await asyncio.wait_for(
                col.update_one(
                    update_query,
                    {"$set": {
                        "repetitions": sm2_result["repetitions"],
                        "ease_factor": sm2_result["ease_factor"],
                        "interval_days": sm2_result["interval_days"],
                        "next_review_at": sm2_result["next_review_at"],
                        "last_reviewed_at": now_iso,
                    }},
                ),
                timeout=2.0,
            )
        except Exception as exc:
            logger.warning(f"Could not update flashcard in MongoDB: {exc}")

    if payload.quality < 3:
        try:
            client = get_supabase_admin_client()
            client.table("weakness_logs").insert({
                "unit_code": card.get("unit_code"),
                "topic_name": card.get("topic", "Flashcard concept"),
                "question_context": card.get("question"),
                "error_pattern": f"Struggled with recall (Score {payload.quality}/5)",
                "difficulty_score": 4,
                "is_resolved": False,
            }).execute()
        except Exception as exc:
            logger.warning(f"Could not log weakness to Supabase: {exc}")

    return {"status": "updated", "sm2": sm2_result}
