import uuid

from fastapi import APIRouter, Query

from app.modules.accounts.dependencies import CurrentUser, SessionDep
from app.modules.notifications import service
from app.modules.notifications.schemas import (
    NotificationListResponse,
    NotificationResponse,
    UnreadCountResponse,
)

router = APIRouter(tags=["notifications"])


@router.get("/me/notifications", response_model=NotificationListResponse)
async def list_my_notifications(
    user: CurrentUser,
    session: SessionDep,
    unread_only: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
) -> NotificationListResponse:
    items, total, unread_count = await service.list_notifications(
        session, user, unread_only=unread_only, page=page, page_size=page_size
    )
    return NotificationListResponse(
        items=[NotificationResponse(**item) for item in items],
        total=total,
        unread_count=unread_count,
    )


@router.get("/me/notifications/unread-count", response_model=UnreadCountResponse)
async def unread_notifications_count(user: CurrentUser, session: SessionDep) -> UnreadCountResponse:
    return UnreadCountResponse(unread_count=await service.count_unread(session, user))


@router.post("/me/notifications/{notification_id}/read", response_model=NotificationResponse)
async def mark_notification_read(
    notification_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
) -> NotificationResponse:
    return NotificationResponse(**await service.mark_read(session, user, notification_id))


@router.post("/me/notifications/read-all", response_model=UnreadCountResponse)
async def mark_all_notifications_read(user: CurrentUser, session: SessionDep) -> UnreadCountResponse:
    await service.mark_all_read(session, user)
    return UnreadCountResponse(unread_count=0)
