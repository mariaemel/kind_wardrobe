from httpx import AsyncClient


async def _enable_volunteer(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.put(
        "/api/v1/me/volunteer-profile",
        headers=headers,
        json={"volunteer_enabled": True, "volunteer_skills": "Могу помогать по выходным"},
    )
    assert response.status_code == 200


async def _create_task(client: AsyncClient, headers: dict[str, str], organization_id, needed: int = 2) -> dict:
    response = await client.post(
        f"/api/v1/organizations/{organization_id}/volunteer-tasks",
        headers=headers,
        json={
            "title": "Помощь в сортировке одежды",
            "help_type": "Сортировка и упаковка вещей",
            "description": "Разобрать вещи",
            "city": "Екатеринбург",
            "address_line": "ул. Ленина, 15",
            "event_date": "2026-11-16",
            "time_from": "12:00:00",
            "time_to": "16:00:00",
            "volunteers_needed": needed,
            "publish": True,
        },
    )
    assert response.status_code == 201
    return response.json()


async def test_new_response_notifies_organization(
    client: AsyncClient, make_user, make_organization, auth_header
) -> None:
    owner = await make_user(name="Владелец")
    volunteer = await make_user(name="Иван")
    org = await make_organization(owner)
    owner_headers = auth_header(owner)
    volunteer_headers = auth_header(volunteer)
    task = await _create_task(client, owner_headers, org.id)
    await _enable_volunteer(client, volunteer_headers)

    applied = await client.post(
        f"/api/v1/volunteer-tasks/{task['id']}/responses",
        headers=volunteer_headers,
    )
    assert applied.status_code == 201
    assert applied.json()["responses_pending"] == 1
    assert applied.json()["responses_total"] == 1

    notifications = await client.get("/api/v1/me/notifications", headers=owner_headers)
    assert notifications.status_code == 200
    body = notifications.json()
    assert body["unread_count"] >= 1
    assert body["items"][0]["type"] == "volunteer_response_new"
    assert "Иван" in body["items"][0]["body"]
    assert "Помощь в сортировке одежды" in body["items"][0]["body"]


async def test_accept_and_reject_notify_volunteer_and_close_recruitment(
    client: AsyncClient, make_user, make_organization, auth_header
) -> None:
    owner = await make_user(name="Организация")
    first = await make_user(name="Анна")
    second = await make_user(name="Илья")
    org = await make_organization(owner, name="Руки")
    owner_headers = auth_header(owner)
    task = await _create_task(client, owner_headers, org.id, needed=1)

    for user in (first, second):
        headers = auth_header(user)
        await _enable_volunteer(client, headers)
        assert (
            await client.post(
                f"/api/v1/volunteer-tasks/{task['id']}/responses",
                headers=headers,
            )
        ).status_code == 201

    listed = await client.get(
        f"/api/v1/organizations/{org.id}/volunteer-tasks/{task['id']}/responses",
        headers=owner_headers,
    )
    assert listed.status_code == 200
    payload = listed.json()
    assert payload["total"] == 2
    assert payload["pending_count"] == 2
    assert payload["volunteers_needed"] == 1
    pending_items = payload["items"]
    first_response = next(item for item in pending_items if item["user_name"] == "Анна")
    second_response = next(item for item in pending_items if item["user_name"] == "Илья")
    assert first_response["can_decide"] is True

    detail = await client.get(
        f"/api/v1/organizations/{org.id}/volunteer-tasks/{task['id']}/responses/{first_response['id']}",
        headers=owner_headers,
    )
    assert detail.status_code == 200
    assert detail.json()["volunteer_skills"] == "Могу помогать по выходным"

    accepted = await client.post(
        f"/api/v1/organizations/{org.id}/volunteer-tasks/{task['id']}/responses/{first_response['id']}/accept",
        headers=owner_headers,
    )
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "accepted"

    task_view = await client.get(
        f"/api/v1/organizations/{org.id}/volunteer-tasks/{task['id']}",
        headers=owner_headers,
    )
    assert task_view.json()["status"] == "recruitment_closed"
    assert task_view.json()["volunteers_accepted"] == 1
    assert task_view.json()["responses_pending"] == 0

    first_notes = await client.get("/api/v1/me/notifications", headers=auth_header(first))
    assert any(item["type"] == "volunteer_response_accepted" for item in first_notes.json()["items"])

    second_notes = await client.get("/api/v1/me/notifications", headers=auth_header(second))
    assert any(item["type"] == "volunteer_response_rejected" for item in second_notes.json()["items"])

    rejected_detail = await client.get(
        f"/api/v1/organizations/{org.id}/volunteer-tasks/{task['id']}/responses/{second_response['id']}",
        headers=owner_headers,
    )
    assert rejected_detail.json()["status"] == "rejected"
    assert rejected_detail.json()["can_decide"] is False


async def test_cancel_participation_notifies_organization(
    client: AsyncClient, make_user, make_organization, auth_header
) -> None:
    owner = await make_user()
    volunteer = await make_user(name="Михаил")
    org = await make_organization(owner)
    owner_headers = auth_header(owner)
    volunteer_headers = auth_header(volunteer)
    task = await _create_task(client, owner_headers, org.id, needed=2)
    await _enable_volunteer(client, volunteer_headers)

    await client.post(f"/api/v1/volunteer-tasks/{task['id']}/responses", headers=volunteer_headers)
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

    await client.post("/api/v1/me/notifications/read-all", headers=owner_headers)
    cancelled = await client.delete(
        f"/api/v1/volunteer-tasks/{task['id']}/responses/me",
        headers=volunteer_headers,
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "recruitment_open"

    notes = await client.get("/api/v1/me/notifications", headers=owner_headers)
    assert any(item["type"] == "volunteer_participation_cancelled" for item in notes.json()["items"])


async def test_cancel_task_notifies_active_volunteers(
    client: AsyncClient, make_user, make_organization, auth_header
) -> None:
    owner = await make_user()
    volunteer = await make_user()
    org = await make_organization(owner, name="Руки")
    owner_headers = auth_header(owner)
    volunteer_headers = auth_header(volunteer)
    task = await _create_task(client, owner_headers, org.id)
    await _enable_volunteer(client, volunteer_headers)
    await client.post(f"/api/v1/volunteer-tasks/{task['id']}/responses", headers=volunteer_headers)

    cancelled = await client.post(
        f"/api/v1/organizations/{org.id}/volunteer-tasks/{task['id']}/cancel",
        headers=owner_headers,
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    notes = await client.get("/api/v1/me/notifications", headers=volunteer_headers)
    assert any(item["type"] == "volunteer_task_cancelled" for item in notes.json()["items"])


async def test_mark_notification_read(
    client: AsyncClient, make_user, make_organization, auth_header
) -> None:
    owner = await make_user()
    volunteer = await make_user()
    org = await make_organization(owner)
    owner_headers = auth_header(owner)
    volunteer_headers = auth_header(volunteer)
    task = await _create_task(client, owner_headers, org.id)
    await _enable_volunteer(client, volunteer_headers)
    await client.post(f"/api/v1/volunteer-tasks/{task['id']}/responses", headers=volunteer_headers)

    listed = await client.get("/api/v1/me/notifications", headers=owner_headers)
    notification_id = listed.json()["items"][0]["id"]
    assert listed.json()["unread_count"] >= 1

    marked = await client.post(
        f"/api/v1/me/notifications/{notification_id}/read",
        headers=owner_headers,
    )
    assert marked.status_code == 200
    assert marked.json()["is_read"] is True

    count = await client.get("/api/v1/me/notifications/unread-count", headers=owner_headers)
    assert count.json()["unread_count"] == 0
