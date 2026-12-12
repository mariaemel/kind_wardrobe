import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.modules.accounts.dependencies import CurrentUser, OptionalUser, SessionDep
from app.modules.volunteering import service
from app.modules.volunteering.catalog import HELP_TYPES
from app.modules.volunteering.schemas import (
    HelpTypesResponse,
    MyVolunteerTaskItem,
    MyVolunteerTasksResponse,
    VolunteerProfileResponse,
    VolunteerProfileUpdateRequest,
    VolunteerResponseItem,
    VolunteerResponsesListResponse,
    VolunteerTaskCreateRequest,
    VolunteerTaskListResponse,
    VolunteerTaskResponse,
    VolunteerTaskUpdateRequest,
)

router = APIRouter(tags=["volunteering"])


@router.get("/volunteer-help-types", response_model=HelpTypesResponse)
async def list_help_types() -> HelpTypesResponse:
    return HelpTypesResponse(items=list(HELP_TYPES))


@router.get("/me/volunteer-profile", response_model=VolunteerProfileResponse)
async def get_volunteer_profile(user: CurrentUser) -> VolunteerProfileResponse:
    return VolunteerProfileResponse(
        volunteer_enabled=user.volunteer_enabled,
        volunteer_skills=user.volunteer_skills,
    )


@router.put("/me/volunteer-profile", response_model=VolunteerProfileResponse)
async def put_volunteer_profile(
    payload: VolunteerProfileUpdateRequest,
    user: CurrentUser,
    session: SessionDep,
) -> VolunteerProfileResponse:
    updated = await service.update_volunteer_profile(session, user, payload)
    return VolunteerProfileResponse(
        volunteer_enabled=updated.volunteer_enabled,
        volunteer_skills=updated.volunteer_skills,
    )


@router.get("/me/volunteer-tasks", response_model=MyVolunteerTasksResponse)
async def my_volunteer_tasks(
    user: CurrentUser,
    session: SessionDep,
    section: str = Query("all"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> MyVolunteerTasksResponse:
    items, total, counts = await service.list_my_tasks(
        session, user, section=section, page=page, page_size=page_size
    )
    return MyVolunteerTasksResponse(
        items=[MyVolunteerTaskItem(**item) for item in items],
        total=total,
        **counts,
    )


@router.get("/volunteer-tasks", response_model=VolunteerTaskListResponse)
async def list_volunteer_tasks(
    session: SessionDep,
    viewer: OptionalUser,
    city: Annotated[list[str] | None, Query()] = None,
    help_type: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> VolunteerTaskListResponse:
    items, total = await service.list_public_tasks(
        session, city=city, help_type=help_type, page=page, page_size=page_size, viewer=viewer
    )
    return VolunteerTaskListResponse(
        items=[VolunteerTaskResponse(**item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/volunteer-tasks/{task_id}", response_model=VolunteerTaskResponse)
async def get_volunteer_task(
    task_id: uuid.UUID,
    session: SessionDep,
    viewer: OptionalUser,
) -> VolunteerTaskResponse:
    return VolunteerTaskResponse(**await service.get_public_task(session, task_id, viewer))


@router.post(
    "/volunteer-tasks/{task_id}/responses",
    response_model=VolunteerTaskResponse,
    status_code=status.HTTP_201_CREATED,
)
async def apply_to_volunteer_task(
    task_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
) -> VolunteerTaskResponse:
    return VolunteerTaskResponse(**await service.apply_to_task(session, task_id, user))


@router.delete("/volunteer-tasks/{task_id}/responses/me", response_model=VolunteerTaskResponse)
async def cancel_volunteer_response(
    task_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
) -> VolunteerTaskResponse:
    return VolunteerTaskResponse(**await service.cancel_my_response(session, task_id, user))


@router.get(
    "/organizations/{organization_id}/volunteer-tasks",
    response_model=VolunteerTaskListResponse,
)
async def list_organization_volunteer_tasks(
    organization_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> VolunteerTaskListResponse:
    items, total = await service.list_org_tasks(
        session,
        organization_id,
        user,
        status=status_filter,
        page=page,
        page_size=page_size,
    )
    return VolunteerTaskListResponse(
        items=[VolunteerTaskResponse(**item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/organizations/{organization_id}/volunteer-tasks",
    response_model=VolunteerTaskResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_organization_volunteer_task(
    organization_id: uuid.UUID,
    payload: VolunteerTaskCreateRequest,
    user: CurrentUser,
    session: SessionDep,
) -> VolunteerTaskResponse:
    return VolunteerTaskResponse(
        **await service.create_task(session, organization_id, user, payload)
    )


@router.get(
    "/organizations/{organization_id}/volunteer-tasks/{task_id}",
    response_model=VolunteerTaskResponse,
)
async def get_organization_volunteer_task(
    organization_id: uuid.UUID,
    task_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
) -> VolunteerTaskResponse:
    return VolunteerTaskResponse(
        **await service.get_org_task(session, organization_id, task_id, user)
    )


@router.patch(
    "/organizations/{organization_id}/volunteer-tasks/{task_id}",
    response_model=VolunteerTaskResponse,
)
async def update_organization_volunteer_task(
    organization_id: uuid.UUID,
    task_id: uuid.UUID,
    payload: VolunteerTaskUpdateRequest,
    user: CurrentUser,
    session: SessionDep,
) -> VolunteerTaskResponse:
    return VolunteerTaskResponse(
        **await service.update_task(session, organization_id, task_id, user, payload)
    )


@router.post(
    "/organizations/{organization_id}/volunteer-tasks/{task_id}/publish",
    response_model=VolunteerTaskResponse,
)
async def publish_organization_volunteer_task(
    organization_id: uuid.UUID,
    task_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
) -> VolunteerTaskResponse:
    return VolunteerTaskResponse(
        **await service.publish_task(session, organization_id, task_id, user)
    )


@router.post(
    "/organizations/{organization_id}/volunteer-tasks/{task_id}/complete",
    response_model=VolunteerTaskResponse,
)
async def complete_organization_volunteer_task(
    organization_id: uuid.UUID,
    task_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
) -> VolunteerTaskResponse:
    return VolunteerTaskResponse(
        **await service.complete_task(session, organization_id, task_id, user)
    )


@router.post(
    "/organizations/{organization_id}/volunteer-tasks/{task_id}/cancel",
    response_model=VolunteerTaskResponse,
)
async def cancel_organization_volunteer_task(
    organization_id: uuid.UUID,
    task_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
) -> VolunteerTaskResponse:
    return VolunteerTaskResponse(
        **await service.cancel_task(session, organization_id, task_id, user)
    )


@router.get(
    "/organizations/{organization_id}/volunteer-tasks/{task_id}/responses",
    response_model=VolunteerResponsesListResponse,
)
async def list_organization_task_responses(
    organization_id: uuid.UUID,
    task_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
) -> VolunteerResponsesListResponse:
    items, counts = await service.list_task_responses(
        session, organization_id, task_id, user, status=status_filter
    )
    return VolunteerResponsesListResponse(
        items=[VolunteerResponseItem(**item) for item in items],
        total=len(items),
        **counts,
    )


@router.get(
    "/organizations/{organization_id}/volunteer-tasks/{task_id}/responses/{response_id}",
    response_model=VolunteerResponseItem,
)
async def get_organization_task_response(
    organization_id: uuid.UUID,
    task_id: uuid.UUID,
    response_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
) -> VolunteerResponseItem:
    return VolunteerResponseItem(
        **await service.get_task_response(session, organization_id, task_id, response_id, user)
    )


@router.post(
    "/organizations/{organization_id}/volunteer-tasks/{task_id}/responses/{response_id}/accept",
    response_model=VolunteerResponseItem,
)
async def accept_organization_task_response(
    organization_id: uuid.UUID,
    task_id: uuid.UUID,
    response_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
) -> VolunteerResponseItem:
    return VolunteerResponseItem(
        **await service.accept_response(session, organization_id, task_id, response_id, user)
    )


@router.post(
    "/organizations/{organization_id}/volunteer-tasks/{task_id}/responses/{response_id}/reject",
    response_model=VolunteerResponseItem,
)
async def reject_organization_task_response(
    organization_id: uuid.UUID,
    task_id: uuid.UUID,
    response_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
) -> VolunteerResponseItem:
    return VolunteerResponseItem(
        **await service.reject_response(session, organization_id, task_id, response_id, user)
    )
