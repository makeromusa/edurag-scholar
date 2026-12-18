from app.api.routers.briefings_router import router as briefings_router
from app.api.routers.chat_router import router as chat_router
from app.api.routers.documents_router import router as documents_router
from app.api.routers.exams_router import router as exams_router
from app.api.routers.flashcards_router import router as flashcards_router
from app.api.routers.professor_router import router as professor_router
from app.api.routers.units_router import router as units_router

__all__ = [
    "briefings_router",
    "chat_router",
    "documents_router",
    "exams_router",
    "flashcards_router",
    "professor_router",
    "units_router",
]
