from datetime import date, time

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import OrganizationAddress, OrganizationMember
from app.modules.organizations.permissions import OrgMemberRole, OrgPermission


async def _enable_volunteer(client: AsyncClient, headers: dict[str, str], skills: str = "Могу помогать по выходным") -> None:
    response = await client.put(
        "/api/v1/me/volunteer-profile",
        headers=headers,
        json={"volunteer_enabled": True, "volunteer_skills": skills},
    )
    assert response.status_code == 200
    assert response.json()["volunteer_enabled"] is True


async def _create_published_task(
    client: AsyncClient,
    headers: dict[str, str],
    organization_id,
    *,
    volunteers_needed: int = 2,
    city: str = "Екатеринбург",
) -> dict:
    response = await client.post(
        f"/api/v1/organizations/{organization_id}/volunteer-tasks",
        headers=headers,
        json={
            "title": "Помочь разобрать вещи на складе",
            "help_type": "Сортировка и упаковка вещей",
            "description": "Разобрать поступившую одежду",
            "requirements": "Готовность к физической работе",
            "notes": "Возьмите перчатки",
            "city": city,
            "address_line": "ул. Ленина, 15",
            "event_date": "2026-11-26",
            "time_from": "11:00:00",
            "time_to": "15:00:00",
            "volunteers_needed": volunteers_needed,
            "publish": True,
        },
    )
    assert response.status_code == 201
    return response.json()


async def test_volunteer_profile_requires_skills(client: AsyncClient, make_user, auth_header) -> None:
    user = await make_user()
    response = await client.put(
        "/api/v1/me/volunteer-profile",
        headers=auth_header(user),
        json={"volunteer_enabled": True},
    )
    assert response.status_code == 422


async def test_volunteer_profile_enable_disable_keeps_skills(
    client: AsyncClient, make_user, auth_header
) -> None:
    user = await make_user()
    headers = auth_header(user)

    enabled = await client.put(
        "/api/v1/me/volunteer-profile",
        headers=headers,
        json={"volunteer_enabled": True, "volunteer_skills": "Есть автомобиль"},
    )
    assert enabled.status_code == 200
    assert enabled.json()["volunteer_skills"] == "Есть автомобиль"

    disabled = await client.put(
        "/api/v1/me/volunteer-profile",
        headers=headers,
        json={"volunteer_enabled": False},
    )
    assert disabled.status_code == 200
    assert disabled.json()["volunteer_enabled"] is False
    assert disabled.json()["volunteer_skills"] == "Есть автомобиль"

    profile = await client.get("/api/v1/profile/me", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["volunteer_enabled"] is False
    assert profile.json()["volunteer_skills"] == "Есть автомобиль"


async def test_org_can_crud_volunteer_tasks(
    client: AsyncClient, make_user, make_organization, auth_header
) -> None:
    owner = await make_user()
    org = await make_organization(owner)
    headers = auth_header(owner)

    created = await client.post(
        f"/api/v1/organizations/{org.id}/volunteer-tasks",
        headers=headers,
        json={
            "title": "Помощь в пункте приёма",
            "help_type": "Помощь в пункте приёма",
            "description": "Встречать людей и принимать вещи",
            "city": "Екатеринбург",
            "address_line": "ул. Мира, 10",
            "event_date": "2026-12-01",
            "time_from": "10:00:00",
            "time_to": "14:00:00",
            "volunteers_needed": 3,
            "publish": False,
        },
    )
    assert created.status_code == 201
    task = created.json()
    assert task["status"] == "draft"
    assert task["volunteers_needed"] == 3

    published = await client.post(
        f"/api/v1/organizations/{org.id}/volunteer-tasks/{task['id']}/publish",
        headers=headers,
    )
    assert published.status_code == 200
    assert published.json()["status"] == "recruitment_open"

    updated = await client.patch(
        f"/api/v1/organizations/{org.id}/volunteer-tasks/{task['id']}",
        headers=headers,
        json={"title": "Помощь на складе"},
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "Помощь на складе"

    listed = await client.get("/api/v1/volunteer-tasks")
    assert listed.status_code == 200
    assert listed.json()["total"] >= 1


async def test_apply_forbidden_without_volunteer_status(
    client: AsyncClient, make_user, make_organization, auth_header
) -> None:
    owner = await make_user()
    volunteer = await make_user()
    org = await make_organization(owner)
    task = await _create_published_task(client, auth_header(owner), org.id)

    response = await client.post(
        f"/api/v1/volunteer-tasks/{task['id']}/responses",
        headers=auth_header(volunteer),
    )
    assert response.status_code == 409


async def test_apply_forbidden_after_cancel_complete_or_full(
    client: AsyncClient, make_user, make_organization, auth_header, session: AsyncSession
) -> None:
    owner = await make_user()
    org = await make_organization(owner)
    owner_headers = auth_header(owner)
    task = await _create_published_task(client, owner_headers, org.id, volunteers_needed=1)

    first = await make_user()
    second = await make_user()
    await _enable_volunteer(client, auth_header(first))
    await _enable_volunteer(client, auth_header(second))

    applied = await client.post(
        f"/api/v1/volunteer-tasks/{task['id']}/responses",
        headers=auth_header(first),
    )
    assert applied.status_code == 201
    response_id = (
        await client.get(
            f"/api/v1/organizations/{org.id}/volunteer-tasks/{task['id']}/responses",
            headers=owner_headers,
        )
    ).json()["items"][0]["id"]

    accepted = await client.post(
        f"/api/v1/organizations/{org.id}/volunteer-tasks/{task['id']}/responses/{response_id}/accept",
        headers=owner_headers,
    )
    assert accepted.status_code == 200

    closed = await client.get(f"/api/v1/volunteer-tasks/{task['id']}")
    assert closed.json()["status"] == "recruitment_closed"
    assert closed.json()["can_apply"] is False

    blocked = await client.post(
        f"/api/v1/volunteer-tasks/{task['id']}/responses",
        headers=auth_header(second),
    )
    assert blocked.status_code == 409

    cancelled_task = await _create_published_task(
        client, owner_headers, org.id, volunteers_needed=2, city="Первоуральск"
    )
    await client.post(
        f"/api/v1/organizations/{org.id}/volunteer-tasks/{cancelled_task['id']}/cancel",
        headers=owner_headers,
    )
    cancel_apply = await client.post(
        f"/api/v1/volunteer-tasks/{cancelled_task['id']}/responses",
        headers=auth_header(second),
    )
    assert cancel_apply.status_code == 409

    completed_task = await _create_published_task(
        client, owner_headers, org.id, volunteers_needed=2, city="Серов"
    )
    await client.post(
        f"/api/v1/organizations/{org.id}/volunteer-tasks/{completed_task['id']}/complete",
        headers=owner_headers,
    )
    complete_apply = await client.post(
        f"/api/v1/volunteer-tasks/{completed_task['id']}/responses",
        headers=auth_header(second),
    )
    assert complete_apply.status_code == 409


async def test_employee_without_manage_permission_cannot_create_task(
    client: AsyncClient, make_user, make_organization, auth_header, session: AsyncSession
) -> None:
    owner = await make_user()
    employee = await make_user()
    org = await make_organization(owner)
    session.add(
        OrganizationMember(
            organization_id=org.id,
            user_id=employee.id,
            role=OrgMemberRole.EMPLOYEE,
            permissions=[OrgPermission.CHAT.value],
        )
    )
    await session.commit()

    response = await client.post(
        f"/api/v1/organizations/{org.id}/volunteer-tasks",
        headers=auth_header(employee),
        json={
            "title": "Помощь",
            "help_type": "Другое",
            "description": "Описание",
            "city": "Екатеринбург",
            "address_line": "ул. Ленина, 1",
            "event_date": "2026-12-10",
            "time_from": "09:00:00",
            "time_to": "12:00:00",
            "volunteers_needed": 1,
            "publish": True,
        },
    )
    assert response.status_code == 403


async def test_create_task_with_address_id(
    client: AsyncClient, make_user, make_organization, auth_header, session: AsyncSession
) -> None:
    owner = await make_user()
    org = await make_organization(owner)
    address = OrganizationAddress(
        organization_id=org.id,
        title="Склад",
        address_line="ул. Ленина, 15",
        city="Екатеринбург",
        working_hours="Пн–Пт 10:00–18:00",
        schedule={},
    )
    session.add(address)
    await session.commit()

    response = await client.post(
        f"/api/v1/organizations/{org.id}/volunteer-tasks",
        headers=auth_header(owner),
        json={
            "title": "Сортировка",
            "help_type": "Сортировка и упаковка вещей",
            "description": "Разобрать вещи",
            "address_id": str(address.id),
            "event_date": "2026-11-26",
            "time_from": "11:00:00",
            "time_to": "15:00:00",
            "volunteers_needed": 5,
            "publish": True,
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["city"] == "Екатеринбург"
    assert body["address_line"] == "ул. Ленина, 15"
    assert body["address_id"] == str(address.id)


async def test_cancel_own_response_reopens_seats(
    client: AsyncClient, make_user, make_organization, auth_header
) -> None:
    owner = await make_user()
    volunteer = await make_user()
    org = await make_organization(owner)
    owner_headers = auth_header(owner)
    task = await _create_published_task(client, owner_headers, org.id, volunteers_needed=1)
    await _enable_volunteer(client, auth_header(volunteer))

    await client.post(
        f"/api/v1/volunteer-tasks/{task['id']}/responses",
        headers=auth_header(volunteer),
    )
    response_id = (
        await client.get(
            f"/api/v1/organizations/{org.id}/volunteer-tasks/{task['id']}/responses",
            headers=owner_headers,
        )
    ).json()["items"][0]["id"]
    await client.post(
        f"/api/v1/organizations/{org.id}/volunteer-tasks/{task['id']}/responses/{response_id}/accept",
        headers=owner_headers,
    )

    cancelled = await client.delete(
        f"/api/v1/volunteer-tasks/{task['id']}/responses/me",
        headers=auth_header(volunteer),
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["viewer_response_status"] == "cancelled_by_user"
    assert cancelled.json()["status"] == "recruitment_open"
    assert cancelled.json()["can_apply"] is True
