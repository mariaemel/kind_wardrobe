from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import NotFoundError, PermissionDeniedError
from app.modules.accounts.models import User
from app.modules.notifications.catalog import NotificationType
from app.modules.notifications.models import Notification
from app.modules.organizations.models import OrganizationMember
from app.modules.organizations.permissions import OrgPermission


def serialize_notification(item: Notification) -> dict:
    return {
        "id": item.id,
        "type": item.type.value,
        "title": item.title,
        "body": item.body,
        "is_read": item.is_read,
        "organization_id": item.organization_id,
        "task_id": item.task_id,
        "response_id": item.response_id,
        "link": item.link,
        "created_at": item.created_at,
    }


async def create_notification(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    type: NotificationType,
    title: str,
    body: str,
    organization_id: uuid.UUID | None = None,
    task_id: uuid.UUID | None = None,
    response_id: uuid.UUID | None = None,
    link: str | None = None,
    commit: bool = False,
) -> Notification:
    item = Notification(
        user_id=user_id,
        type=type,
        title=title,
        body=body,
        organization_id=organization_id,
        task_id=task_id,
        response_id=response_id,
        link=link,
    )
    session.add(item)
    if commit:
        await session.commit()
        await session.refresh(item)
    return item


async def create_notifications(
    session: AsyncSession,
    *,
    user_ids: list[uuid.UUID],
    type: NotificationType,
    title: str,
    body: str,
    organization_id: uuid.UUID | None = None,
    task_id: uuid.UUID | None = None,
    response_id: uuid.UUID | None = None,
    link: str | None = None,
) -> None:
    unique_ids = list(dict.fromkeys(user_ids))
    for user_id in unique_ids:
        await create_notification(
            session,
            user_id=user_id,
            type=type,
            title=title,
            body=body,
            organization_id=organization_id,
            task_id=task_id,
            response_id=response_id,
            link=link,
            commit=False,
        )


async def list_reviewer_user_ids(session: AsyncSession, organization_id: uuid.UUID) -> list[uuid.UUID]:
    result = await session.execute(
        select(OrganizationMember)
        .options(selectinload(OrganizationMember.user))
        .where(OrganizationMember.organization_id == organization_id)
    )
    return [
        member.user_id
        for member in result.scalars().all()
        if member.has_permission(OrgPermission.REVIEW_VOLUNTEER_RESPONSES)
    ]


async def list_notifications(
    session: AsyncSession,
    user: User,
    *,
    unread_only: bool = False,
    page: int = 1,
    page_size: int = 50,
) -> tuple[list[dict], int, int]:
    query = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        query = query.where(Notification.is_read.is_(False))
    query = query.order_by(Notification.created_at.desc())

    total = int(
        (
            await session.execute(
                select(func.count()).select_from(query.order_by(None).subquery())
            )
        ).scalar_one()
    )
    unread_count = await count_unread(session, user)
    result = await session.execute(query.offset((page - 1) * page_size).limit(page_size))
    items = [serialize_notification(item) for item in result.scalars().all()]
    return items, total, unread_count


async def count_unread(session: AsyncSession, user: User) -> int:
    result = await session.execute(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == user.id, Notification.is_read.is_(False))
    )
    return int(result.scalar_one())


async def mark_read(session: AsyncSession, user: User, notification_id: uuid.UUID) -> dict:
    item = await session.get(Notification, notification_id)
    if item is None:
        raise NotFoundError("Уведомление не найдено")
    if item.user_id != user.id:
        raise PermissionDeniedError("Уведомление недоступно")
    if not item.is_read:
        item.is_read = True
        item.read_at = datetime.now(UTC)
        session.add(item)
        await session.commit()
        await session.refresh(item)
    return serialize_notification(item)


async def mark_all_read(session: AsyncSession, user: User) -> int:
    result = await session.execute(
        select(Notification).where(Notification.user_id == user.id, Notification.is_read.is_(False))
    )
    now = datetime.now(UTC)
    items = list(result.scalars().all())
    for item in items:
        item.is_read = True
        item.read_at = now
        session.add(item)
    if items:
        await session.commit()
    return len(items)
