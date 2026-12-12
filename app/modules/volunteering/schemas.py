import uuid
from datetime import date, datetime, time

from pydantic import BaseModel, Field, field_validator, model_validator

from app.modules.volunteering.catalog import HELP_TYPES


class VolunteerProfileUpdateRequest(BaseModel):
    volunteer_enabled: bool
    volunteer_skills: str | None = Field(default=None, max_length=2000)

    @field_validator("volunteer_skills")
    @classmethod
    def strip_skills(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @model_validator(mode="after")
    def require_skills_when_enabled(self) -> "VolunteerProfileUpdateRequest":
        if self.volunteer_enabled and not self.volunteer_skills:
            raise ValueError("Укажите, как вы можете помогать")
        return self


class VolunteerProfileResponse(BaseModel):
    volunteer_enabled: bool
    volunteer_skills: str | None


class VolunteerTaskCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    help_type: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=5000)
    requirements: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=2000)
    address_id: uuid.UUID | None = None
    city: str | None = Field(default=None, max_length=100)
    address_line: str | None = Field(default=None, max_length=300)
    event_date: date
    time_from: time
    time_to: time
    volunteers_needed: int = Field(ge=1, le=500)
    publish: bool = False

    @field_validator("title", "help_type", "description", "requirements", "notes", "city", "address_line")
    @classmethod
    def strip_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @model_validator(mode="after")
    def validate_task(self) -> "VolunteerTaskCreateRequest":
        if self.help_type not in HELP_TYPES:
            raise ValueError("Некорректный вид помощи")
        if self.time_to <= self.time_from:
            raise ValueError("Время окончания должно быть позже времени начала")
        if self.address_id is None and (not self.city or not self.address_line):
            raise ValueError("Укажите пункт приёма или город и адрес")
        return self


class VolunteerTaskUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    help_type: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, min_length=1, max_length=5000)
    requirements: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=2000)
    address_id: uuid.UUID | None = None
    city: str | None = Field(default=None, max_length=100)
    address_line: str | None = Field(default=None, max_length=300)
    event_date: date | None = None
    time_from: time | None = None
    time_to: time | None = None
    volunteers_needed: int | None = Field(default=None, ge=1, le=500)

    @field_validator("title", "help_type", "description", "requirements", "notes", "city", "address_line")
    @classmethod
    def strip_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @model_validator(mode="after")
    def require_fields(self) -> "VolunteerTaskUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("Укажите хотя бы одно поле")
        if self.help_type is not None and self.help_type not in HELP_TYPES:
            raise ValueError("Некорректный вид помощи")
        return self


class OrganizationBrief(BaseModel):
    id: uuid.UUID
    name: str
    logo_url: str | None = None


class VolunteerTaskResponse(BaseModel):
    id: uuid.UUID
    organization: OrganizationBrief
    title: str
    help_type: str
    description: str
    requirements: str | None
    notes: str | None
    city: str
    address_line: str
    address_id: uuid.UUID | None
    event_date: date
    time_from: time
    time_to: time
    volunteers_needed: int
    volunteers_accepted: int
    seats_left: int
    responses_total: int = 0
    responses_pending: int = 0
    status: str
    status_label: str
    viewer_response_status: str | None = None
    viewer_response_status_label: str | None = None
    can_apply: bool = False
    created_at: datetime
    updated_at: datetime


class VolunteerTaskListResponse(BaseModel):
    items: list[VolunteerTaskResponse]
    total: int
    page: int
    page_size: int


class VolunteerResponseItem(BaseModel):
    id: uuid.UUID
    task_id: uuid.UUID
    user_id: uuid.UUID
    user_name: str
    user_city: str | None
    user_avatar_url: str | None = None
    volunteer_skills: str | None
    status: str
    status_label: str
    can_decide: bool = False
    decided_at: datetime | None = None
    cancelled_at: datetime | None = None
    created_at: datetime
    task_title: str | None = None
    task_event_date: date | None = None
    task_time_from: time | None = None
    task_time_to: time | None = None
    task_address_line: str | None = None
    volunteers_accepted: int | None = None
    volunteers_needed: int | None = None


class VolunteerResponsesListResponse(BaseModel):
    items: list[VolunteerResponseItem]
    total: int
    pending_count: int = 0
    accepted_count: int = 0
    rejected_count: int = 0
    volunteers_accepted: int = 0
    volunteers_needed: int = 0


class HelpTypesResponse(BaseModel):
    items: list[str]


class MyVolunteerTaskItem(BaseModel):
    id: uuid.UUID
    task_id: uuid.UUID
    title: str
    organization_name: str
    city: str
    event_date: date
    status: str
    status_label: str
    response_status: str
    response_status_label: str
    created_at: datetime


class MyVolunteerTasksResponse(BaseModel):
    items: list[MyVolunteerTaskItem]
    total: int
    pending_count: int = 0
    active_count: int = 0
    completed_count: int = 0
