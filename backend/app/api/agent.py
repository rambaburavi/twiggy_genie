"""Genie AI agent REST and SSE streaming endpoints."""

import json
from typing import Iterator

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agent.genie import (
    AgentConfigError,
    AgentTransientError,
    reset_session_history,
    run_agent_turn,
    run_agent_turn_stream,
)
from app.database import get_db
from app.models.user import User
from app.security.auth import get_current_user

router = APIRouter(prefix="/api/agent", tags=["agent"])


class AgentChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: str = Field(default="default", min_length=1, max_length=64)


@router.post("/chat")
def chat_endpoint(
    payload: AgentChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    try:
        result = run_agent_turn(db, current_user, payload.message, session_id=payload.session_id)
        return {
            "reply": result.reply,
            "tool_trace": result.tool_trace,
            "cart": result.cart,
            "latency_ms": result.latency_ms,
            "usage": {
                "input_tokens": result.input_tokens,
                "output_tokens": result.output_tokens,
            },
        }
    except (AgentConfigError, AgentTransientError) as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Agent error: {exc}") from exc


@router.post("/chat/stream")
def chat_stream_endpoint(
    payload: AgentChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    def event_generator() -> Iterator[str]:
        try:
            for event in run_agent_turn_stream(db, current_user, payload.message, session_id=payload.session_id):
                yield f"data: {json.dumps(event)}\n\n"
        except (AgentConfigError, AgentTransientError) as exc:
            yield f"data: {json.dumps({'type': 'error', 'detail': str(exc)})}\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'detail': f'Agent error: {exc}'})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.post("/reset")
def reset_chat_endpoint(
    session_id: str = "default",
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    reset_session_history(current_user.id, session_id=session_id)
    return {"message": "Conversation reset."}
