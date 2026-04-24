from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.services.session import session_service

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


class CreateSessionRequest(BaseModel):
    id: str
    user_id: str = "demo_user"
    title: str = "新对话"


class UpdateSessionRequest(BaseModel):
    title: str
    messages: list[dict[str, Any]]


@router.get("")
def list_sessions(user_id: str = "demo_user", limit: int = 50) -> list[dict]:
    return session_service.list(user_id, limit)


@router.post("")
def create_session(req: CreateSessionRequest) -> dict:
    return session_service.create(req.id, req.user_id, req.title)


@router.get("/{session_id}")
def get_session(session_id: str) -> dict:
    result = session_service.get(session_id)
    if not result:
        raise HTTPException(status_code=404, detail="Session not found")
    return result


@router.put("/{session_id}")
def update_session(session_id: str, req: UpdateSessionRequest) -> dict:
    result = session_service.update(session_id, req.title, req.messages)
    if not result:
        raise HTTPException(status_code=404, detail="Session not found")
    return result


@router.delete("/{session_id}")
def delete_session(session_id: str) -> dict:
    ok = session_service.delete(session_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Session not found")
    return {"ok": True}
