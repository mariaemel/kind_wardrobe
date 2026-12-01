from __future__ import annotations

DAY_ORDER = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)

DAY_LABELS = {
    "monday": "Пн",
    "tuesday": "Вт",
    "wednesday": "Ср",
    "thursday": "Чт",
    "friday": "Пт",
    "saturday": "Сб",
    "sunday": "Вс",
}


def empty_schedule() -> dict[str, dict]:
    return {
        day: {"is_open": False, "from": None, "to": None}
        for day in DAY_ORDER
    }


def normalize_schedule(raw: dict | None) -> dict[str, dict]:
    schedule = empty_schedule()
    if not raw:
        return schedule
    for day in DAY_ORDER:
        value = raw.get(day) or {}
        is_open = bool(value.get("is_open"))
        start = value.get("from")
        end = value.get("to")
        if is_open:
            if not start or not end:
                raise ValueError(f"Для дня «{DAY_LABELS[day]}» укажите время начала и окончания")
            schedule[day] = {"is_open": True, "from": str(start), "to": str(end)}
        else:
            schedule[day] = {"is_open": False, "from": None, "to": None}
    return schedule


def format_working_hours(schedule: dict | None) -> str:
    normalized = normalize_schedule(schedule)

    groups: list[tuple[list[int], str, str]] = []

    for index, day in enumerate(DAY_ORDER):
        value = normalized[day]

        if not value["is_open"]:
            continue

        start = value["from"] or ""
        end = value["to"] or ""

        if (
            groups
            and groups[-1][0][-1] == index - 1
            and groups[-1][1] == start
            and groups[-1][2] == end
        ):
            groups[-1][0].append(index)
        else:
            groups.append(([index], start, end))

    if not groups:
        return "По договорённости"

    parts: list[str] = []

    for indices, start, end in groups:
        if len(indices) == 7:
            label = "Ежедневно"
        elif len(indices) == 1:
            label = DAY_LABELS[DAY_ORDER[indices[0]]]
        else:
            first_day = DAY_LABELS[DAY_ORDER[indices[0]]]
            last_day = DAY_LABELS[DAY_ORDER[indices[-1]]]
            label = f"{first_day}-{last_day}"

        parts.append(f"{label} {start}–{end}")

    return ", ".join(parts)
