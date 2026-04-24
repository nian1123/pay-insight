from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    user_id: str = Field(default="demo_user")
    role: str = Field(default="operator")
    level: str = Field(default="low")
    session_id: str | None = None
