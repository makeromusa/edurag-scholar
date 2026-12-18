from fastapi import APIRouter

from app.api.routers import (
    briefings_router,
    chat_router,
    documents_router,
    exams_router,
    flashcards_router,
    professor_router,
    units_router,
)

router = APIRouter()
router.include_router(units_router)
router.include_router(documents_router)
router.include_router(chat_router)
router.include_router(flashcards_router)
router.include_router(exams_router)
router.include_router(briefings_router)
router.include_router(professor_router)
