from enum import StrEnum


class VolunteerTaskStatus(StrEnum):
    DRAFT = "draft"
    RECRUITMENT_OPEN = "recruitment_open"
    RECRUITMENT_CLOSED = "recruitment_closed"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class VolunteerResponseStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    CANCELLED_BY_USER = "cancelled_by_user"
    COMPLETED = "completed"


HELP_TYPES: list[str] = [
    "Сортировка и упаковка вещей",
    "Сортировка и подготовка вещей",
    "Перевозка и погрузка",
    "Помощь на мероприятиях",
    "Помощь в пункте приёма",
    "Фото и отчётность",
    "Другое",
]

TASK_STATUS_LABELS: dict[VolunteerTaskStatus, str] = {
    VolunteerTaskStatus.DRAFT: "Черновик",
    VolunteerTaskStatus.RECRUITMENT_OPEN: "Набор открыт",
    VolunteerTaskStatus.RECRUITMENT_CLOSED: "Набор завершён",
    VolunteerTaskStatus.COMPLETED: "Выполнено",
    VolunteerTaskStatus.CANCELLED: "Отменено",
}

RESPONSE_STATUS_LABELS: dict[VolunteerResponseStatus, str] = {
    VolunteerResponseStatus.PENDING: "На рассмотрении",
    VolunteerResponseStatus.ACCEPTED: "Принят",
    VolunteerResponseStatus.REJECTED: "Отклонён",
    VolunteerResponseStatus.CANCELLED_BY_USER: "Отменён вами",
    VolunteerResponseStatus.COMPLETED: "Выполнено",
}

ACTIVE_RESPONSE_STATUSES = frozenset(
    {
        VolunteerResponseStatus.PENDING,
        VolunteerResponseStatus.ACCEPTED,
    }
)
