from enum import StrEnum


class NotificationType(StrEnum):
    VOLUNTEER_RESPONSE_NEW = "volunteer_response_new"
    VOLUNTEER_RESPONSE_ACCEPTED = "volunteer_response_accepted"
    VOLUNTEER_RESPONSE_REJECTED = "volunteer_response_rejected"
    VOLUNTEER_TASK_CANCELLED = "volunteer_task_cancelled"
    VOLUNTEER_TASK_UPDATED = "volunteer_task_updated"
    VOLUNTEER_PARTICIPATION_CANCELLED = "volunteer_participation_cancelled"
    VOLUNTEER_TASK_COMPLETED = "volunteer_task_completed"
