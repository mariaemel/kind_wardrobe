from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accounts.models import User
from app.modules.notifications.catalog import NotificationType
from app.modules.notifications import service as notifications_service
from app.modules.volunteering.catalog import VolunteerResponseStatus
from app.modules.volunteering.models import VolunteerResponse, VolunteerTask


def _org_responses_link(organization_id: uuid.UUID, task_id: uuid.UUID) -> str:
    return f"/organizations/{organization_id}/volunteer-tasks/{task_id}/responses"


def _org_response_link(
    organization_id: uuid.UUID, task_id: uuid.UUID, response_id: uuid.UUID
) -> str:
    return f"/organizations/{organization_id}/volunteer-tasks/{task_id}/responses/{response_id}"


def _volunteer_task_link(task_id: uuid.UUID) -> str:
    return f"/volunteer-tasks/{task_id}"


def _volunteer_history_link() -> str:
    return "/me/volunteer-tasks?section=history"


async def notify_new_response(
    session: AsyncSession,
    *,
    task: VolunteerTask,
    volunteer: User,
    response_id: uuid.UUID,
) -> None:
    reviewer_ids = await notifications_service.list_reviewer_user_ids(session, task.organization_id)
    if not reviewer_ids:
        return
    await notifications_service.create_notifications(
        session,
        user_ids=reviewer_ids,
        type=NotificationType.VOLUNTEER_RESPONSE_NEW,
        title="Новый отклик на задачу",
        body=f"Пользователь «{volunteer.name}» откликнулся на задачу «{task.title}».",
        organization_id=task.organization_id,
        task_id=task.id,
        response_id=response_id,
        link=_org_response_link(task.organization_id, task.id, response_id),
    )


async def notify_response_accepted(
    session: AsyncSession,
    *,
    task: VolunteerTask,
    volunteer_id: uuid.UUID,
    response_id: uuid.UUID,
) -> None:
    org_name = task.organization.name
    await notifications_service.create_notification(
        session,
        user_id=volunteer_id,
        type=NotificationType.VOLUNTEER_RESPONSE_ACCEPTED,
        title="Вас выбрали для выполнения задачи",
        body=f"Организация «{org_name}» одобрила ваш отклик на задачу «{task.title}».",
        organization_id=task.organization_id,
        task_id=task.id,
        response_id=response_id,
        link=_volunteer_task_link(task.id),
    )


async def notify_response_rejected(
    session: AsyncSession,
    *,
    task: VolunteerTask,
    volunteer_id: uuid.UUID,
    response_id: uuid.UUID,
) -> None:
    org_name = task.organization.name
    await notifications_service.create_notification(
        session,
        user_id=volunteer_id,
        type=NotificationType.VOLUNTEER_RESPONSE_REJECTED,
        title="Отклик на задачу отклонён",
        body=f"Организация «{org_name}» отклонила ваш отклик на задачу «{task.title}».",
        organization_id=task.organization_id,
        task_id=task.id,
        response_id=response_id,
        link=_volunteer_history_link(),
    )


async def notify_participation_cancelled(
    session: AsyncSession,
    *,
    task: VolunteerTask,
    volunteer: User,
    response_id: uuid.UUID,
) -> None:
    reviewer_ids = await notifications_service.list_reviewer_user_ids(session, task.organization_id)
    if not reviewer_ids:
        return
    await notifications_service.create_notifications(
        session,
        user_ids=reviewer_ids,
        type=NotificationType.VOLUNTEER_PARTICIPATION_CANCELLED,
        title="Отмена участия в задаче",
        body=f"Волонтёр «{volunteer.name}» отказался от участия в задаче «{task.title}».",
        organization_id=task.organization_id,
        task_id=task.id,
        response_id=response_id,
        link=_org_responses_link(task.organization_id, task.id),
    )


async def notify_task_cancelled(session: AsyncSession, *, task: VolunteerTask) -> None:
    result = await session.execute(
        select(VolunteerResponse).where(
            VolunteerResponse.task_id == task.id,
            VolunteerResponse.status.in_(
                (
                    VolunteerResponseStatus.PENDING,
                    VolunteerResponseStatus.ACCEPTED,
                )
            ),
        )
    )
    responses = list(result.scalars().all())
    if not responses:
        return
    org_name = task.organization.name
    for response in responses:
        await notifications_service.create_notification(
            session,
            user_id=response.user_id,
            type=NotificationType.VOLUNTEER_TASK_CANCELLED,
            title="Волонтёрская задача отменена",
            body=f"Организация «{org_name}» отменила задачу «{task.title}».",
            organization_id=task.organization_id,
            task_id=task.id,
            response_id=response.id,
            link=_volunteer_history_link(),
        )


async def notify_task_completed(session: AsyncSession, *, task: VolunteerTask) -> None:
    result = await session.execute(
        select(VolunteerResponse).where(
            VolunteerResponse.task_id == task.id,
            VolunteerResponse.status == VolunteerResponseStatus.COMPLETED,
        )
    )
    responses = list(result.scalars().all())
    org_name = task.organization.name
    for response in responses:
        await notifications_service.create_notification(
            session,
            user_id=response.user_id,
            type=NotificationType.VOLUNTEER_TASK_COMPLETED,
            title="Задача завершена",
            body=f"Организация «{org_name}» отметила задачу «{task.title}» выполненной.",
            organization_id=task.organization_id,
            task_id=task.id,
            response_id=response.id,
            link=_volunteer_task_link(task.id),
        )


async def notify_task_updated(
    session: AsyncSession,
    *,
    task: VolunteerTask,
    recipient_ids: list[uuid.UUID],
) -> None:
    if not recipient_ids:
        return
    org_name = task.organization.name
    await notifications_service.create_notifications(
        session,
        user_ids=recipient_ids,
        type=NotificationType.VOLUNTEER_TASK_UPDATED,
        title="Изменения в волонтёрской задаче",
        body=(
            f"Организация «{org_name}» изменила дату, время или место задачи «{task.title}»."
        ),
        organization_id=task.organization_id,
        task_id=task.id,
        link=_volunteer_task_link(task.id),
    )


async def notify_auto_rejected(
    session: AsyncSession,
    *,
    task: VolunteerTask,
    responses: list[VolunteerResponse],
) -> None:
    org_name = task.organization.name
    for response in responses:
        await notifications_service.create_notification(
            session,
            user_id=response.user_id,
            type=NotificationType.VOLUNTEER_RESPONSE_REJECTED,
            title="Отклик на задачу отклонён",
            body=(
                f"Организация «{org_name}» набрала нужное количество волонтёров "
                f"на задачу «{task.title}»."
            ),
            organization_id=task.organization_id,
            task_id=task.id,
            response_id=response.id,
            link=_volunteer_history_link(),
        )
