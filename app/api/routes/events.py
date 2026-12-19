from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.services.event_consumer import process_domain_event

router = APIRouter(tags=["Domain events"])


@router.get("/dapr/subscribe", include_in_schema=False)
async def subscriptions():
    return [
        {"pubsubname": "kafka-pubsub", "topic": "macro.data.updated", "route": "/events/macro"},
        {"pubsubname": "kafka-pubsub", "topic": "centralbank.policy.updated", "route": "/events/centralbank"},
        {"pubsubname": "kafka-pubsub", "topic": "cot.positioning.updated", "route": "/events/cot"},
    ]


@router.post("/events/{source}")
async def receive_event(source: str, request: Request, session: AsyncSession = Depends(get_session)):
    body = await request.json()
    result = await process_domain_event(session, body)
    await session.commit()
    if result.get("status") == "DROP":
        return {"status": "DROP"}
    return {"status": "SUCCESS", "result": result}
