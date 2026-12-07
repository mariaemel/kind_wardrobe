from fastapi import APIRouter, File, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accounts import profile_service
from app.modules.accounts.cities import City
from app.modules.accounts.dependencies import CurrentUser, SessionDep
from app.modules.accounts.models import User
from app.modules.accounts.schemas import CitiesResponse, ProfileResponse, ProfileUpdateRequest

router = APIRouter(tags=["profile"])


async def to_profile_response(session: AsyncSession, user: User) -> ProfileResponse:
    eco = await profile_service.profile_eco_tracker(session, user)
    return ProfileResponse(
        id=user.id,
        email=user.email,
        name=user.name,
        city=user.city,
        about=user.about,
        avatar_url=user.avatar_url,
        volunteer_enabled=user.volunteer_enabled,
        volunteer_skills=user.volunteer_skills,
        items_saved=eco["items_saved"],
        items_received=eco["items_received"],
        items_transferred=eco["items_transferred"],
        system_role=user.system_role.value,
        created_at=user.created_at,
    )


@router.get("/cities", response_model=CitiesResponse)
async def list_cities() -> CitiesResponse:
    return CitiesResponse(cities=[city.value for city in City])


@router.get("/profile/me", response_model=ProfileResponse)
async def get_my_profile(user: CurrentUser, session: SessionDep) -> ProfileResponse:
    return await to_profile_response(session, user)


@router.patch("/profile/me", response_model=ProfileResponse)
async def update_my_profile(
    payload: ProfileUpdateRequest, user: CurrentUser, session: SessionDep
) -> ProfileResponse:
    updated = await profile_service.update_profile(session, user, payload)
    return await to_profile_response(session, updated)


@router.post("/profile/me/avatar", response_model=ProfileResponse)
async def upload_my_avatar(
    user: CurrentUser,
    session: SessionDep,
    file: UploadFile = File(...),
) -> ProfileResponse:
    updated = await profile_service.update_avatar(session, user, file)
    return await to_profile_response(session, updated)


@router.delete("/profile/me/avatar", response_model=ProfileResponse, status_code=status.HTTP_200_OK)
async def delete_my_avatar(user: CurrentUser, session: SessionDep) -> ProfileResponse:
    updated = await profile_service.delete_avatar(session, user)
    return await to_profile_response(session, updated)
