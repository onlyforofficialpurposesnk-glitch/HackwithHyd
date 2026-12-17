import uuid
from datetime import UTC, datetime

from pgvector.sqlalchemy import Vector
from pydantic import EmailStr
from sqlalchemy import JSON, Column, Text, UniqueConstraint
from sqlmodel import Field, Relationship, SQLModel


def get_datetime_utc() -> datetime:
    return datetime.now(UTC)


# Shared properties
class UserBase(SQLModel):
    email: EmailStr = Field(unique=True, index=True, max_length=255)
    is_active: bool = True
    is_superuser: bool = False
    full_name: str | None = Field(default=None, max_length=255)


# Properties to receive via API on creation
class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=128)


class UserRegister(SQLModel):
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=255)


# Properties to receive via API on update, all are optional
class UserUpdate(SQLModel):
    email: EmailStr | None = Field(default=None, max_length=255)
    is_active: bool | None = None
    is_superuser: bool | None = None
    full_name: str | None = Field(default=None, max_length=255)
    password: str | None = Field(default=None, min_length=8, max_length=128)


class UserUpdateMe(SQLModel):
    full_name: str | None = Field(default=None, max_length=255)
    email: EmailStr | None = Field(default=None, max_length=255)


class UpdatePassword(SQLModel):
    current_password: str = Field(min_length=8, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


# Database model, database table inferred from class name
class User(UserBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    hashed_password: str
    created_at: datetime | None = Field(default_factory=get_datetime_utc)
    team_id: uuid.UUID | None = Field(
        default=None, foreign_key="team.id", nullable=True, ondelete="SET NULL"
    )
    items: list[Item] = Relationship(back_populates="owner", cascade_delete=True)


# Properties to return via API, id is always required
class UserPublic(UserBase):
    id: uuid.UUID
    created_at: datetime | None = None


class UsersPublic(SQLModel):
    data: list[UserPublic]
    count: int


# Shared properties
class ItemBase(SQLModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)


# Properties to receive on item creation
class ItemCreate(ItemBase):
    pass


# Properties to receive on item update
class ItemUpdate(SQLModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)


# Database model, database table inferred from class name
class Item(ItemBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    created_at: datetime | None = Field(default_factory=get_datetime_utc)
    owner_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE"
    )
    owner: User | None = Relationship(back_populates="items")


# Properties to return via API, id is always required
class ItemPublic(ItemBase):
    id: uuid.UUID
    owner_id: uuid.UUID
    created_at: datetime | None = None


class ItemsPublic(SQLModel):
    data: list[ItemPublic]
    count: int


# Generic message
class Message(SQLModel):
    message: str


# JSON payload containing access token
class Token(SQLModel):
    access_token: str
    token_type: str = "bearer"


# Contents of JWT token
class TokenPayload(SQLModel):
    sub: str | None = None


class NewPassword(SQLModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)


# ---------------------------------------------------------------------------
# FeedbackIQ
# Every row below belongs to exactly one team. All queries filter by team_id.
# ---------------------------------------------------------------------------

CATEGORIES = (
    "bug",
    "feature_request",
    "performance",
    "ui_ux",
    "positive",
    "other",
)
SENTIMENTS = ("positive", "negative", "neutral")
EMBED_DIM = 384


class Team(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str = Field(max_length=255)
    # One Hindsight memory bank per team; never shared between teams.
    hindsight_bank_id: str = Field(unique=True, max_length=100)
    created_at: datetime = Field(default_factory=get_datetime_utc)


class Theme(SQLModel, table=True):
    """A recurring problem or request, found by grouping similar feedback."""

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    team_id: uuid.UUID = Field(foreign_key="team.id", index=True, ondelete="CASCADE")
    name: str = Field(max_length=120)
    centroid: list[float] = Field(sa_column=Column(Vector(EMBED_DIM), nullable=False))
    size: int = 0
    first_seen: datetime | None = None
    last_seen: datetime | None = None
    created_at: datetime = Field(default_factory=get_datetime_utc)


class ThemePublic(SQLModel):
    id: uuid.UUID
    name: str
    size: int
    first_seen: datetime | None
    last_seen: datetime | None
    created_at: datetime
    negative: int = 0
    positive: int = 0
    neutral: int = 0
    top_category: str | None = None


class ThemesPublic(SQLModel):
    data: list[ThemePublic]
    count: int


class TeamPublic(SQLModel):
    id: uuid.UUID
    name: str
    created_at: datetime


class UploadBatch(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    team_id: uuid.UUID = Field(foreign_key="team.id", index=True, ondelete="CASCADE")
    filename: str = Field(max_length=255)
    created_at: datetime = Field(default_factory=get_datetime_utc)
    rows_total: int = 0
    rows_kept: int = 0
    rows_empty: int = 0
    rows_junk: int = 0
    rows_duplicate: int = 0
    rows_bad_date: int = 0
    rows_pii_redacted: int = 0
    text_column: str | None = Field(default=None, max_length=255)
    date_column: str | None = Field(default=None, max_length=255)


class UploadBatchPublic(SQLModel):
    id: uuid.UUID
    filename: str
    created_at: datetime
    rows_total: int
    rows_kept: int
    rows_empty: int
    rows_junk: int
    rows_duplicate: int
    rows_bad_date: int
    rows_pii_redacted: int
    text_column: str | None
    date_column: str | None


class UploadResult(SQLModel):
    batch: UploadBatchPublic
    warnings: list[str]


class FeedbackCreate(SQLModel):
    text: str = Field(min_length=1, max_length=5000)
    source: str | None = Field(default=None, max_length=100)
    received_at: datetime | None = None


class Feedback(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("team_id", "text_hash", name="uq_feedback_team_text"),
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    team_id: uuid.UUID = Field(foreign_key="team.id", index=True, ondelete="CASCADE")
    batch_id: uuid.UUID | None = Field(
        default=None, foreign_key="uploadbatch.id", index=True, ondelete="SET NULL"
    )
    text: str = Field(sa_column=Column(Text, nullable=False))
    text_hash: str = Field(max_length=64)
    source: str | None = Field(default=None, max_length=100)
    received_at: datetime = Field(default_factory=get_datetime_utc, index=True)
    created_at: datetime = Field(default_factory=get_datetime_utc)
    pii_redacted: bool = False
    # Filled by the analysis stage (Groq). None until analysed.
    category: str | None = Field(default=None, max_length=32, index=True)
    sentiment: str | None = Field(default=None, max_length=16, index=True)
    analysis_status: str = Field(default="pending", max_length=16, index=True)
    # Short problem phrase from the LLM, e.g. "slow login on mobile".
    issue: str | None = Field(default=None, max_length=120)
    analysed_at: datetime | None = None
    theme_id: uuid.UUID | None = Field(
        default=None, foreign_key="theme.id", index=True, ondelete="SET NULL"
    )
    # bge-small-en-v1.5 embedding of the issue phrase (local, never sent out).
    embedding: list[float] | None = Field(
        default=None, sa_column=Column(Vector(EMBED_DIM), nullable=True)
    )


class FeedbackPublic(SQLModel):
    id: uuid.UUID
    batch_id: uuid.UUID | None
    text: str
    source: str | None
    received_at: datetime
    created_at: datetime
    pii_redacted: bool
    category: str | None
    sentiment: str | None
    analysis_status: str
    issue: str | None
    theme_id: uuid.UUID | None


class FeedbacksPublic(SQLModel):
    data: list[FeedbackPublic]
    count: int


class ProductUpdateCreate(SQLModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    released_at: datetime


class ProductUpdate(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    team_id: uuid.UUID = Field(foreign_key="team.id", index=True, ondelete="CASCADE")
    title: str = Field(max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    released_at: datetime = Field(index=True)
    created_at: datetime = Field(default_factory=get_datetime_utc)


class ProductUpdatePublic(SQLModel):
    id: uuid.UUID
    title: str
    description: str | None
    released_at: datetime
    created_at: datetime


class ProductUpdatesPublic(SQLModel):
    data: list[ProductUpdatePublic]
    count: int


class AnalysisStatus(SQLModel):
    pending: int
    processing: int
    done: int
    failed: int
    running: bool


class Insight(SQLModel, table=True):
    """What the agent concluded about one theme after one analysis run:
    what it recalled from Hindsight, the new evidence, what changed (numbers
    computed in code) and the recommendation (citing verified feedback ids)."""

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    team_id: uuid.UUID = Field(foreign_key="team.id", index=True, ondelete="CASCADE")
    theme_id: uuid.UUID | None = Field(
        default=None, foreign_key="theme.id", index=True, ondelete="SET NULL"
    )
    run_id: uuid.UUID = Field(index=True)
    theme_name: str = Field(max_length=120)
    status: str = Field(max_length=20)
    new_reports: int = 0
    total_reports: int = 0
    previous_period: int = 0
    current_period: int = 0
    previous_negative_share: float = 0
    current_negative_share: float = 0
    memory_used: bool = False
    recalled: list[dict] = Field(default_factory=list, sa_column=Column(JSON))
    what_changed: str = Field(sa_column=Column(Text, nullable=False))
    recommendation: str | None = Field(default=None, sa_column=Column(Text))
    evidence_ids: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    confidence: str | None = Field(default=None, max_length=10)
    retained: bool = False
    created_at: datetime = Field(default_factory=get_datetime_utc, index=True)


class InsightPublic(SQLModel):
    id: uuid.UUID
    theme_id: uuid.UUID | None
    run_id: uuid.UUID
    theme_name: str
    status: str
    new_reports: int
    total_reports: int
    previous_period: int
    current_period: int
    previous_negative_share: float
    current_negative_share: float
    memory_used: bool
    recalled: list[dict]
    what_changed: str
    recommendation: str | None
    evidence_ids: list[str]
    confidence: str | None
    retained: bool
    created_at: datetime


class InsightsPublic(SQLModel):
    data: list[InsightPublic]
    count: int
