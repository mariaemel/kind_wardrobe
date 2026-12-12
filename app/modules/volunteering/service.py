from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError
from app.modules.accounts.models import User
from app.modules.organizations.models import Organization, OrganizationAddress
from app.modules.organizations.permissions import OrgPermission
from app.modules.organizations import service as org_service
from app.modules.volunteering.catalog import (
    ACTIVE_RESPONSE_STATUSES,
    RESPONSE_STATUS_LABELS,
    TASK_STATUS_LABELS,
    VolunteerResponseStatus,
    VolunteerTaskStatus,
)
from app.modules.volunteering import notifications as volunteer_notifications
from app.modules.volunteering.models import VolunteerResponse, VolunteerTask
from app.modules.volunteering.schemas import (
    VolunteerProfileUpdateRequest,
    VolunteerTaskCreateRequest,
    VolunteerTaskUpdateRequest,
)

PUBLIC_TASK_STATUSES = frozenset(
    {
        VolunteerTaskStatus.RECRUITMENT_OPEN,
        VolunteerTaskStatus.RECRUITMENT_CLOSED,
        VolunteerTaskStatus.COMPLETED,
        VolunteerTaskStatus.CANCELLED,
    }
)

CLOSED_FOR_APPLY = frozenset(
    {
        VolunteerTaskStatus.DRAFT,
        VolunteerTaskStatus.RECRUITMENT_CLOSED,
        VolunteerTaskStatus.COMPLETED,
        VolunteerTaskStatus.CANCELLED,
    }
)


async def update_volunteer_profile(
    session: AsyncSession, user: User, payload: VolunteerProfileUpdateRequest
) -> User:
    user.volunteer_enabled = payload.volunteer_enabled
    if payload.volunteer_enabled:
        user.volunteer_skills = payload.volunteer_skills
    elif payload.volunteer_skills is not None:
        user.volunteer_skills = payload.volunteer_skills
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


async def _require_org_permission(
    session: AsyncSession, organization_id: uuid.UUID, user: User, permission: OrgPermission
) -> Organization:
    return await org_service._require_permission(session, organization_id, user, permission)


async def _load_address(
    session: AsyncSession, organization_id: uuid.UUID, address_id: uuid.UUID
) -> OrganizationAddress:
    address = await session.get(OrganizationAddress, address_id)
    if address is None or address.organization_id != organization_id:
        raise NotFoundError("Пункт приёма не найден")
    return address


async def _resolve_location(
    session: AsyncSession,
    organization_id: uuid.UUID,
    *,
    address_id: uuid.UUID | None,
    city: str | None,
    address_line: str | None,
) -> tuple[uuid.UUID | None, str, str]:
    if address_id is not None:
        address = await _load_address(session, organization_id, address_id)
        return address.id, address.city, address.address_line
    if not city or not address_line:
        raise ConflictError("Укажите пункт приёма или город и адрес")
    return None, city, address_line


async def _accepted_count(session: AsyncSession, task_id: uuid.UUID) -> int:
    result = await session.execute(
        select(func.count())
        .select_from(VolunteerResponse)
        .where(
            VolunteerResponse.task_id == task_id,
            VolunteerResponse.status.in_(
                (
                    VolunteerResponseStatus.ACCEPTED,
                    VolunteerResponseStatus.COMPLETED,
                )
            ),
        )
    )
    return int(result.scalar_one())


async def _response_status_count(
    session: AsyncSession, task_id: uuid.UUID, status: VolunteerResponseStatus
) -> int:
    result = await session.execute(
        select(func.count())
        .select_from(VolunteerResponse)
        .where(VolunteerResponse.task_id == task_id, VolunteerResponse.status == status)
    )
    return int(result.scalar_one())


async def _responses_total(session: AsyncSession, task_id: uuid.UUID) -> int:
    result = await session.execute(
        select(func.count())
        .select_from(VolunteerResponse)
        .where(VolunteerResponse.task_id == task_id)
    )
    return int(result.scalar_one())


async def _viewer_response(
    session: AsyncSession, task_id: uuid.UUID, user_id: uuid.UUID | None
) -> VolunteerResponse | None:
    if user_id is None:
        return None
    result = await session.execute(
        select(VolunteerResponse).where(
            VolunteerResponse.task_id == task_id,
            VolunteerResponse.user_id == user_id,
        )
    )
    return result.scalar_one_or_none()


def _can_apply(
    task: VolunteerTask,
    *,
    accepted: int,
    viewer: User | None,
    response: VolunteerResponse | None,
) -> bool:
    if task.status != VolunteerTaskStatus.RECRUITMENT_OPEN:
        return False
    if accepted >= task.volunteers_needed:
        return False
    if viewer is None or not viewer.volunteer_enabled:
        return False
    if response is None:
        return True
    if response.status == VolunteerResponseStatus.CANCELLED_BY_USER:
        return True
    return False


def serialize_task(
    task: VolunteerTask,
    *,
    accepted: int,
    viewer: User | None = None,
    response: VolunteerResponse | None = None,
    responses_total: int = 0,
    responses_pending: int = 0,
) -> dict:
    seats_left = max(task.volunteers_needed - accepted, 0)
    response_status = response.status.value if response is not None else None
    response_label = (
        RESPONSE_STATUS_LABELS[response.status] if response is not None else None
    )
    return {
        "id": task.id,
        "organization": {
            "id": task.organization.id,
            "name": task.organization.name,
            "logo_url": task.organization.logo_url,
        },
        "title": task.title,
        "help_type": task.help_type,
        "description": task.description,
        "requirements": task.requirements,
        "notes": task.notes,
        "city": task.city,
        "address_line": task.address_line,
        "address_id": task.address_id,
        "event_date": task.event_date,
        "time_from": task.time_from,
        "time_to": task.time_to,
        "volunteers_needed": task.volunteers_needed,
        "volunteers_accepted": accepted,
        "seats_left": seats_left,
        "responses_total": responses_total,
        "responses_pending": responses_pending,
        "status": task.status.value,
        "status_label": TASK_STATUS_LABELS[task.status],
        "viewer_response_status": response_status,
        "viewer_response_status_label": response_label,
        "can_apply": _can_apply(task, accepted=accepted, viewer=viewer, response=response),
        "created_at": task.created_at,
        "updated_at": task.updated_at,
    }


async def _serialize_task(
    session: AsyncSession,
    task: VolunteerTask,
    *,
    viewer: User | None = None,
    response: VolunteerResponse | None = None,
) -> dict:
    accepted = await _accepted_count(session, task.id)
    if response is None and viewer is not None:
        response = await _viewer_response(session, task.id, viewer.id)
    return serialize_task(
        task,
        accepted=accepted,
        viewer=viewer,
        response=response,
        responses_total=await _responses_total(session, task.id),
        responses_pending=await _response_status_count(
            session, task.id, VolunteerResponseStatus.PENDING
        ),
    )


def _serialize_response_item(
    response: VolunteerResponse,
    volunteer: User,
    task: VolunteerTask,
    *,
    accepted: int,
    can_decide: bool = False,
) -> dict:
    return {
        "id": response.id,
        "task_id": response.task_id,
        "user_id": volunteer.id,
        "user_name": volunteer.name,
        "user_city": volunteer.city,
        "user_avatar_url": volunteer.avatar_url,
        "volunteer_skills": volunteer.volunteer_skills,
        "status": response.status.value,
        "status_label": RESPONSE_STATUS_LABELS[response.status],
        "can_decide": can_decide,
        "decided_at": response.decided_at,
        "cancelled_at": response.cancelled_at,
        "created_at": response.created_at,
        "task_title": task.title,
        "task_event_date": task.event_date,
        "task_time_from": task.time_from,
        "task_time_to": task.time_to,
        "task_address_line": task.address_line,
        "volunteers_accepted": accepted,
        "volunteers_needed": task.volunteers_needed,
    }


async def _load_task(
    session: AsyncSession,
    task_id: uuid.UUID,
    *,
    organization_id: uuid.UUID | None = None,
    include_draft: bool = False,
) -> VolunteerTask:
    result = await session.execute(
        select(VolunteerTask)
        .options(selectinload(VolunteerTask.organization))
        .where(VolunteerTask.id == task_id)
    )
    task = result.scalar_one_or_none()
    if task is None:
        raise NotFoundError("Волонтёрская задача не найдена")
    if organization_id is not None and task.organization_id != organization_id:
        raise NotFoundError("Волонтёрская задача не найдена")
    if not include_draft and task.status == VolunteerTaskStatus.DRAFT:
        raise NotFoundError("Волонтёрская задача не найдена")
    return task


async def create_task(
    session: AsyncSession,
    organization_id: uuid.UUID,
    user: User,
    payload: VolunteerTaskCreateRequest,
) -> dict:
    await _require_org_permission(session, organization_id, user, OrgPermission.MANAGE_VOLUNTEER_TASKS)
    address_id, city, address_line = await _resolve_location(
        session,
        organization_id,
        address_id=payload.address_id,
        city=payload.city,
        address_line=payload.address_line,
    )
    now = datetime.now(UTC)
    status = VolunteerTaskStatus.RECRUITMENT_OPEN if payload.publish else VolunteerTaskStatus.DRAFT
    task = VolunteerTask(
        organization_id=organization_id,
        created_by_id=user.id,
        address_id=address_id,
        title=payload.title,
        help_type=payload.help_type,
        description=payload.description,
        requirements=payload.requirements,
        notes=payload.notes,
        city=city,
        address_line=address_line,
        event_date=payload.event_date,
        time_from=payload.time_from,
        time_to=payload.time_to,
        volunteers_needed=payload.volunteers_needed,
        status=status,
        published_at=now if payload.publish else None,
    )
    session.add(task)
    await session.commit()
    task = await _load_task(session, task.id, organization_id=organization_id, include_draft=True)
    return await _serialize_task(session, task, viewer=user)


async def update_task(
    session: AsyncSession,
    organization_id: uuid.UUID,
    task_id: uuid.UUID,
    user: User,
    payload: VolunteerTaskUpdateRequest,
) -> dict:
    await _require_org_permission(session, organization_id, user, OrgPermission.MANAGE_VOLUNTEER_TASKS)
    task = await _load_task(session, task_id, organization_id=organization_id, include_draft=True)
    if task.status in {VolunteerTaskStatus.COMPLETED, VolunteerTaskStatus.CANCELLED}:
        raise ConflictError("Нельзя изменить завершённую или отменённую задачу")

    before = (task.event_date, task.time_from, task.time_to, task.city, task.address_line)
    data = payload.model_dump(exclude_unset=True)
    if "address_id" in data or "city" in data or "address_line" in data:
        address_id, city, address_line = await _resolve_location(
            session,
            organization_id,
            address_id=data.get("address_id", task.address_id),
            city=data.get("city", task.city),
            address_line=data.get("address_line", task.address_line),
        )
        task.address_id = address_id
        task.city = city
        task.address_line = address_line
        data.pop("address_id", None)
        data.pop("city", None)
        data.pop("address_line", None)

    time_from = data.get("time_from", task.time_from)
    time_to = data.get("time_to", task.time_to)
    if time_to <= time_from:
        raise ConflictError("Время окончания должно быть позже времени начала")

    if "volunteers_needed" in data:
        accepted = await _accepted_count(session, task.id)
        if data["volunteers_needed"] < accepted:
            raise ConflictError("Количество мест не может быть меньше числа принятых волонтёров")

    for field, value in data.items():
        setattr(task, field, value)

    session.add(task)
    await session.commit()

    if "volunteers_needed" in payload.model_fields_set:
        await _sync_recruitment_status(session, task.id)

    task = await _load_task(session, task.id, organization_id=organization_id, include_draft=True)
    after = (task.event_date, task.time_from, task.time_to, task.city, task.address_line)
    if before != after and task.status != VolunteerTaskStatus.DRAFT:
        active = await session.execute(
            select(VolunteerResponse.user_id).where(
                VolunteerResponse.task_id == task.id,
                VolunteerResponse.status.in_(
                    (
                        VolunteerResponseStatus.PENDING,
                        VolunteerResponseStatus.ACCEPTED,
                    )
                ),
            )
        )
        await volunteer_notifications.notify_task_updated(
            session,
            task=task,
            recipient_ids=[row[0] for row in active.all()],
        )
        await session.commit()

    return await _serialize_task(session, task, viewer=user)


async def publish_task(
    session: AsyncSession, organization_id: uuid.UUID, task_id: uuid.UUID, user: User
) -> dict:
    await _require_org_permission(session, organization_id, user, OrgPermission.MANAGE_VOLUNTEER_TASKS)
    task = await _load_task(session, task_id, organization_id=organization_id, include_draft=True)
    if task.status != VolunteerTaskStatus.DRAFT:
        raise ConflictError("Опубликовать можно только черновик")
    task.status = VolunteerTaskStatus.RECRUITMENT_OPEN
    task.published_at = datetime.now(UTC)
    session.add(task)
    await session.commit()
    task = await _load_task(session, task.id, organization_id=organization_id, include_draft=True)
    return await _serialize_task(session, task, viewer=user)


async def complete_task(
    session: AsyncSession, organization_id: uuid.UUID, task_id: uuid.UUID, user: User
) -> dict:
    await _require_org_permission(session, organization_id, user, OrgPermission.MANAGE_VOLUNTEER_TASKS)
    task = await _load_task(session, task_id, organization_id=organization_id, include_draft=True)
    if task.status in {VolunteerTaskStatus.COMPLETED, VolunteerTaskStatus.CANCELLED, VolunteerTaskStatus.DRAFT}:
        raise ConflictError("Задачу нельзя отметить выполненной в текущем статусе")

    now = datetime.now(UTC)
    task.status = VolunteerTaskStatus.COMPLETED
    task.completed_at = now
    result = await session.execute(
        select(VolunteerResponse).where(
            VolunteerResponse.task_id == task.id,
            VolunteerResponse.status == VolunteerResponseStatus.ACCEPTED,
        )
    )
    for response in result.scalars().all():
        response.status = VolunteerResponseStatus.COMPLETED
        response.decided_at = response.decided_at or now
        session.add(response)
    session.add(task)
    await session.commit()
    task = await _load_task(session, task.id, organization_id=organization_id, include_draft=True)
    await volunteer_notifications.notify_task_completed(session, task=task)
    await session.commit()
    return await _serialize_task(session, task, viewer=user)


async def cancel_task(
    session: AsyncSession, organization_id: uuid.UUID, task_id: uuid.UUID, user: User
) -> dict:
    await _require_org_permission(session, organization_id, user, OrgPermission.MANAGE_VOLUNTEER_TASKS)
    task = await _load_task(session, task_id, organization_id=organization_id, include_draft=True)
    if task.status in {VolunteerTaskStatus.COMPLETED, VolunteerTaskStatus.CANCELLED}:
        raise ConflictError("Задачу нельзя отменить в текущем статусе")
    await volunteer_notifications.notify_task_cancelled(session, task=task)
    task.status = VolunteerTaskStatus.CANCELLED
    task.cancelled_at = datetime.now(UTC)
    session.add(task)
    await session.commit()
    task = await _load_task(session, task.id, organization_id=organization_id, include_draft=True)
    return await _serialize_task(session, task, viewer=user)


async def _sync_recruitment_status(session: AsyncSession, task_id: uuid.UUID) -> VolunteerTask:
    task = await _load_task(session, task_id, include_draft=True)
    if task.status in {
        VolunteerTaskStatus.DRAFT,
        VolunteerTaskStatus.COMPLETED,
        VolunteerTaskStatus.CANCELLED,
    }:
        return task

    accepted = await _accepted_count(session, task.id)
    if accepted >= task.volunteers_needed:
        if task.status != VolunteerTaskStatus.RECRUITMENT_CLOSED:
            task.status = VolunteerTaskStatus.RECRUITMENT_CLOSED
            session.add(task)
            pending = await session.execute(
                select(VolunteerResponse).where(
                    VolunteerResponse.task_id == task.id,
                    VolunteerResponse.status == VolunteerResponseStatus.PENDING,
                )
            )
            now = datetime.now(UTC)
            rejected = list(pending.scalars().all())
            for response in rejected:
                response.status = VolunteerResponseStatus.REJECTED
                response.decided_at = now
                session.add(response)
            if rejected:
                await volunteer_notifications.notify_auto_rejected(
                    session, task=task, responses=rejected
                )
            await session.commit()
    elif task.status == VolunteerTaskStatus.RECRUITMENT_CLOSED:
        task.status = VolunteerTaskStatus.RECRUITMENT_OPEN
        session.add(task)
        await session.commit()
    return await _load_task(session, task.id, include_draft=True)


def _org_tasks_query(organization_id: uuid.UUID, status: str | None) -> Select[tuple[VolunteerTask]]:
    query = (
        select(VolunteerTask)
        .options(selectinload(VolunteerTask.organization))
        .where(VolunteerTask.organization_id == organization_id)
    )
    if status:
        query = query.where(VolunteerTask.status == VolunteerTaskStatus(status))
    return query.order_by(VolunteerTask.event_date.desc(), VolunteerTask.created_at.desc())


async def list_org_tasks(
    session: AsyncSession,
    organization_id: uuid.UUID,
    user: User,
    *,
    status: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int]:
    membership = await org_service.get_membership(session, organization_id, user.id)
    if membership is None or not membership.has_permission(OrgPermission.MANAGE_VOLUNTEER_TASKS):
        if membership is None or not membership.has_permission(OrgPermission.REVIEW_VOLUNTEER_RESPONSES):
            raise PermissionDeniedError("Недостаточно прав для просмотра задач")
    if status is not None:
        try:
            VolunteerTaskStatus(status)
        except ValueError as exc:
            raise ConflictError("Некорректный статус задачи") from exc

    base = _org_tasks_query(organization_id, status)
    total = int(
        (
            await session.execute(
                select(func.count()).select_from(base.order_by(None).subquery())
            )
        ).scalar_one()
    )
    result = await session.execute(base.offset((page - 1) * page_size).limit(page_size))
    tasks = list(result.scalars().all())
    items: list[dict] = []
    for task in tasks:
        items.append(await _serialize_task(session, task, viewer=user))
    return items, total


async def get_org_task(
    session: AsyncSession, organization_id: uuid.UUID, task_id: uuid.UUID, user: User
) -> dict:
    membership = await org_service.get_membership(session, organization_id, user.id)
    if membership is None or (
        not membership.has_permission(OrgPermission.MANAGE_VOLUNTEER_TASKS)
        and not membership.has_permission(OrgPermission.REVIEW_VOLUNTEER_RESPONSES)
    ):
        raise PermissionDeniedError("Недостаточно прав для просмотра задачи")
    task = await _load_task(session, task_id, organization_id=organization_id, include_draft=True)
    return await _serialize_task(session, task, viewer=user)


async def list_public_tasks(
    session: AsyncSession,
    *,
    city: list[str] | None = None,
    help_type: str | None = None,
    page: int = 1,
    page_size: int = 20,
    viewer: User | None = None,
) -> tuple[list[dict], int]:
    query = (
        select(VolunteerTask)
        .options(selectinload(VolunteerTask.organization))
        .where(VolunteerTask.status.in_(tuple(PUBLIC_TASK_STATUSES)))
    )
    if city:
        query = query.where(VolunteerTask.city.in_(city))
    if help_type:
        query = query.where(VolunteerTask.help_type == help_type)
    query = query.order_by(VolunteerTask.event_date.asc(), VolunteerTask.created_at.desc())

    total = int(
        (
            await session.execute(
                select(func.count()).select_from(query.order_by(None).subquery())
            )
        ).scalar_one()
    )
    result = await session.execute(query.offset((page - 1) * page_size).limit(page_size))
    tasks = list(result.scalars().all())
    items: list[dict] = []
    for task in tasks:
        items.append(await _serialize_task(session, task, viewer=viewer))
    return items, total


async def get_public_task(
    session: AsyncSession, task_id: uuid.UUID, viewer: User | None = None
) -> dict:
    task = await _load_task(session, task_id, include_draft=False)
    return await _serialize_task(session, task, viewer=viewer)


async def apply_to_task(session: AsyncSession, task_id: uuid.UUID, user: User) -> dict:
    if not user.volunteer_enabled:
        raise ConflictError("Включите статус «Хочу помогать как волонтёр»")
    task = await _load_task(session, task_id, include_draft=False)
    if task.status in CLOSED_FOR_APPLY or task.status != VolunteerTaskStatus.RECRUITMENT_OPEN:
        raise ConflictError("Набор на задачу закрыт, отклик недоступен")

    accepted = await _accepted_count(session, task.id)
    if accepted >= task.volunteers_needed:
        raise ConflictError("Набор на задачу закрыт, отклик недоступен")

    existing = await _viewer_response(session, task.id, user.id)
    if existing is not None:
        if existing.status == VolunteerResponseStatus.REJECTED:
            raise ConflictError("Отклонённый отклик нельзя отправить повторно")
        if existing.status in ACTIVE_RESPONSE_STATUSES:
            raise ConflictError("У вас уже есть отклик на эту задачу")
        if existing.status == VolunteerResponseStatus.COMPLETED:
            raise ConflictError("У вас уже есть отклик на эту задачу")
        if existing.status == VolunteerResponseStatus.CANCELLED_BY_USER:
            existing.status = VolunteerResponseStatus.PENDING
            existing.cancelled_at = None
            existing.decided_at = None
            session.add(existing)
            await session.flush()
            response = existing
        else:
            raise ConflictError("У вас уже есть отклик на эту задачу")
    else:
        response = VolunteerResponse(
            task_id=task.id,
            user_id=user.id,
            status=VolunteerResponseStatus.PENDING,
        )
        session.add(response)
        await session.flush()

    await volunteer_notifications.notify_new_response(
        session, task=task, volunteer=user, response_id=response.id
    )
    await session.commit()

    task = await _load_task(session, task.id)
    return await _serialize_task(session, task, viewer=user, response=response)


async def cancel_my_response(session: AsyncSession, task_id: uuid.UUID, user: User) -> dict:
    task = await _load_task(session, task_id, include_draft=False)
    if task.status in {VolunteerTaskStatus.COMPLETED, VolunteerTaskStatus.CANCELLED}:
        raise ConflictError("Нельзя отменить отклик по завершённой или отменённой задаче")
    response = await _viewer_response(session, task.id, user.id)
    if response is None or response.status not in ACTIVE_RESPONSE_STATUSES:
        raise ConflictError("Нет активного отклика для отмены")

    was_accepted = response.status == VolunteerResponseStatus.ACCEPTED
    response.status = VolunteerResponseStatus.CANCELLED_BY_USER
    response.cancelled_at = datetime.now(UTC)
    session.add(response)
    if was_accepted:
        await volunteer_notifications.notify_participation_cancelled(
            session, task=task, volunteer=user, response_id=response.id
        )
    await session.commit()

    if was_accepted:
        await _sync_recruitment_status(session, task.id)

    task = await _load_task(session, task.id)
    return await _serialize_task(session, task, viewer=user)


def _can_decide_response(task: VolunteerTask, response: VolunteerResponse) -> bool:
    return (
        response.status == VolunteerResponseStatus.PENDING
        and task.status == VolunteerTaskStatus.RECRUITMENT_OPEN
    )


async def list_task_responses(
    session: AsyncSession,
    organization_id: uuid.UUID,
    task_id: uuid.UUID,
    user: User,
    *,
    status: str | None = None,
) -> tuple[list[dict], dict[str, int]]:
    await _require_org_permission(
        session, organization_id, user, OrgPermission.REVIEW_VOLUNTEER_RESPONSES
    )
    task = await _load_task(session, task_id, organization_id=organization_id, include_draft=True)
    query = (
        select(VolunteerResponse, User)
        .join(User, User.id == VolunteerResponse.user_id)
        .where(VolunteerResponse.task_id == task_id)
    )
    if status:
        try:
            status_enum = VolunteerResponseStatus(status)
        except ValueError as exc:
            raise ConflictError("Некорректный статус отклика") from exc
        query = query.where(VolunteerResponse.status == status_enum)
    query = query.order_by(VolunteerResponse.created_at.asc())

    result = await session.execute(query)
    accepted = await _accepted_count(session, task.id)
    items: list[dict] = []
    for response, volunteer in result.all():
        items.append(
            _serialize_response_item(
                response,
                volunteer,
                task,
                accepted=accepted,
                can_decide=_can_decide_response(task, response),
            )
        )
    counts = {
        "pending_count": await _response_status_count(
            session, task.id, VolunteerResponseStatus.PENDING
        ),
        "accepted_count": await _response_status_count(
            session, task.id, VolunteerResponseStatus.ACCEPTED
        ),
        "rejected_count": await _response_status_count(
            session, task.id, VolunteerResponseStatus.REJECTED
        ),
        "volunteers_accepted": accepted,
        "volunteers_needed": task.volunteers_needed,
    }
    return items, counts


async def get_task_response(
    session: AsyncSession,
    organization_id: uuid.UUID,
    task_id: uuid.UUID,
    response_id: uuid.UUID,
    user: User,
) -> dict:
    await _require_org_permission(
        session, organization_id, user, OrgPermission.REVIEW_VOLUNTEER_RESPONSES
    )
    task = await _load_task(session, task_id, organization_id=organization_id, include_draft=True)
    response = await session.get(VolunteerResponse, response_id)
    if response is None or response.task_id != task.id:
        raise NotFoundError("Отклик не найден")
    volunteer = await session.get(User, response.user_id)
    if volunteer is None:
        raise NotFoundError("Отклик не найден")
    accepted = await _accepted_count(session, task.id)
    return _serialize_response_item(
        response,
        volunteer,
        task,
        accepted=accepted,
        can_decide=_can_decide_response(task, response),
    )


async def accept_response(
    session: AsyncSession,
    organization_id: uuid.UUID,
    task_id: uuid.UUID,
    response_id: uuid.UUID,
    user: User,
) -> dict:
    await _require_org_permission(
        session, organization_id, user, OrgPermission.REVIEW_VOLUNTEER_RESPONSES
    )
    task = await _load_task(session, task_id, organization_id=organization_id, include_draft=True)
    if task.status in {
        VolunteerTaskStatus.COMPLETED,
        VolunteerTaskStatus.CANCELLED,
        VolunteerTaskStatus.DRAFT,
    }:
        raise ConflictError("Нельзя принять отклик в текущем статусе задачи")

    response = await session.get(VolunteerResponse, response_id)
    if response is None or response.task_id != task.id:
        raise NotFoundError("Отклик не найден")
    if response.status != VolunteerResponseStatus.PENDING:
        raise ConflictError("Принять можно только отклик на рассмотрении")

    accepted = await _accepted_count(session, task.id)
    if accepted >= task.volunteers_needed:
        raise ConflictError("Свободных мест нет")

    response.status = VolunteerResponseStatus.ACCEPTED
    response.decided_at = datetime.now(UTC)
    session.add(response)
    await volunteer_notifications.notify_response_accepted(
        session, task=task, volunteer_id=response.user_id, response_id=response.id
    )
    await session.commit()
    await _sync_recruitment_status(session, task.id)

    task = await _load_task(session, task.id, organization_id=organization_id, include_draft=True)
    volunteer = await session.get(User, response.user_id)
    await session.refresh(response)
    return _serialize_response_item(
        response,
        volunteer or user,
        task,
        accepted=await _accepted_count(session, task.id),
        can_decide=False,
    )


async def reject_response(
    session: AsyncSession,
    organization_id: uuid.UUID,
    task_id: uuid.UUID,
    response_id: uuid.UUID,
    user: User,
) -> dict:
    await _require_org_permission(
        session, organization_id, user, OrgPermission.REVIEW_VOLUNTEER_RESPONSES
    )
    task = await _load_task(session, task_id, organization_id=organization_id, include_draft=True)
    if task.status in {VolunteerTaskStatus.COMPLETED, VolunteerTaskStatus.CANCELLED}:
        raise ConflictError("Нельзя отклонить отклик в текущем статусе задачи")

    response = await session.get(VolunteerResponse, response_id)
    if response is None or response.task_id != task.id:
        raise NotFoundError("Отклик не найден")
    if response.status != VolunteerResponseStatus.PENDING:
        raise ConflictError("Отклонить можно только отклик на рассмотрении")

    response.status = VolunteerResponseStatus.REJECTED
    response.decided_at = datetime.now(UTC)
    session.add(response)
    await volunteer_notifications.notify_response_rejected(
        session, task=task, volunteer_id=response.user_id, response_id=response.id
    )
    await session.commit()

    volunteer = await session.get(User, response.user_id)
    await session.refresh(response)
    return _serialize_response_item(
        response,
        volunteer or user,
        task,
        accepted=await _accepted_count(session, task.id),
        can_decide=False,
    )


async def list_my_tasks(
    session: AsyncSession,
    user: User,
    *,
    section: str = "all",
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int, dict[str, int]]:
    query = (
        select(VolunteerResponse, VolunteerTask, Organization)
        .join(VolunteerTask, VolunteerTask.id == VolunteerResponse.task_id)
        .join(Organization, Organization.id == VolunteerTask.organization_id)
        .where(VolunteerResponse.user_id == user.id)
    )

    if section == "pending":
        query = query.where(VolunteerResponse.status == VolunteerResponseStatus.PENDING)
    elif section == "active":
        query = query.where(
            VolunteerResponse.status == VolunteerResponseStatus.ACCEPTED,
            VolunteerTask.status.in_(
                (
                    VolunteerTaskStatus.RECRUITMENT_OPEN,
                    VolunteerTaskStatus.RECRUITMENT_CLOSED,
                )
            ),
        )
    elif section == "completed":
        query = query.where(
            or_(
                VolunteerResponse.status == VolunteerResponseStatus.COMPLETED,
                VolunteerTask.status == VolunteerTaskStatus.COMPLETED,
            ),
            VolunteerResponse.status.in_(
                (
                    VolunteerResponseStatus.ACCEPTED,
                    VolunteerResponseStatus.COMPLETED,
                )
            ),
        )
    elif section == "history":
        query = query.where(
            or_(
                VolunteerResponse.status.in_(
                    (
                        VolunteerResponseStatus.REJECTED,
                        VolunteerResponseStatus.CANCELLED_BY_USER,
                    )
                ),
                VolunteerTask.status == VolunteerTaskStatus.CANCELLED,
            )
        )
    elif section != "all":
        raise ConflictError("Некорректный раздел задач")

    query = query.order_by(VolunteerResponse.created_at.desc())
    total = int(
        (
            await session.execute(
                select(func.count()).select_from(query.order_by(None).subquery())
            )
        ).scalar_one()
    )
    result = await session.execute(query.offset((page - 1) * page_size).limit(page_size))
    items: list[dict] = []
    for response, task, organization in result.all():
        items.append(
            {
                "id": response.id,
                "task_id": task.id,
                "title": task.title,
                "organization_name": organization.name,
                "city": task.city,
                "event_date": task.event_date,
                "status": task.status.value,
                "status_label": TASK_STATUS_LABELS[task.status],
                "response_status": response.status.value,
                "response_status_label": RESPONSE_STATUS_LABELS[response.status],
                "created_at": response.created_at,
            }
        )

    counts = await _my_task_counts(session, user.id)
    return items, total, counts


async def _my_task_counts(session: AsyncSession, user_id: uuid.UUID) -> dict[str, int]:
    pending = int(
        (
            await session.execute(
                select(func.count())
                .select_from(VolunteerResponse)
                .where(
                    VolunteerResponse.user_id == user_id,
                    VolunteerResponse.status == VolunteerResponseStatus.PENDING,
                )
            )
        ).scalar_one()
    )
    active = int(
        (
            await session.execute(
                select(func.count())
                .select_from(VolunteerResponse)
                .join(VolunteerTask, VolunteerTask.id == VolunteerResponse.task_id)
                .where(
                    VolunteerResponse.user_id == user_id,
                    VolunteerResponse.status == VolunteerResponseStatus.ACCEPTED,
                    VolunteerTask.status.in_(
                        (
                            VolunteerTaskStatus.RECRUITMENT_OPEN,
                            VolunteerTaskStatus.RECRUITMENT_CLOSED,
                        )
                    ),
                )
            )
        ).scalar_one()
    )
    completed = int(
        (
            await session.execute(
                select(func.count())
                .select_from(VolunteerResponse)
                .where(
                    VolunteerResponse.user_id == user_id,
                    VolunteerResponse.status == VolunteerResponseStatus.COMPLETED,
                )
            )
        ).scalar_one()
    )
    return {"pending_count": pending, "active_count": active, "completed_count": completed}
