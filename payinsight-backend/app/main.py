from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.chat import router as chat_router
from app.api.sessions import router as sessions_router
from app.core.config import settings
from app.services.audit import audit_service
from app.services.retrieval import retrieval_service
from app.services.session import session_service

app = FastAPI(title="PayInsight Backend", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat_router)
app.include_router(sessions_router)


@app.on_event("startup")
async def startup() -> None:
    try:
        audit_service.init_db()
    except Exception:
        pass
    try:
        session_service.init_db()
    except Exception:
        pass
    try:
        await retrieval_service.init_collections()
    except Exception:
        pass


@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "service": settings.app_name,
        "env": settings.env,
        "llm_base_url": settings.llm_base_url,
        "llm_model_name": settings.llm_model_name,
        "cube_api_url": settings.cube_api_url,
    }


@app.get("/api/audit/latest")
def latest_audit(limit: int = 20) -> list[dict]:
    return audit_service.latest(limit=limit)
