import re
from datetime import datetime
from enum import Enum
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, field_serializer, field_validator

TIMEZONE = ZoneInfo("America/Sao_Paulo")

YOUTUBE_URL_RE = re.compile(
    r"^(https?://)?(www\.|m\.|music\.)?(youtube\.com|youtu\.be)/.+",
    re.IGNORECASE,
)


class Status(str, Enum):
    STARTING = "STARTING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    NOT_FOUND = "NOT_FOUND"
    FAILED = "FAILED"


class YoutubeLinkRequest(BaseModel):
    url: str = Field(examples=["https://www.youtube.com/watch?v=dQw4w9WgXcQ"])

    @field_validator("url")
    @classmethod
    def validate_youtube_url(cls, value: str) -> str:
        value = value.strip()
        if not YOUTUBE_URL_RE.match(value):
            raise ValueError("Invalid YouTube URL format. Please provide a valid URL.")
        return value


class YoutubeResponse(BaseModel):
    message: str
    filePath: str = Field(description="'<id>/<arquivo>.mp3', usado em GET /api/download/{id}/{arquivo}")
    status: Status
    timestamp: datetime = Field(default_factory=lambda: datetime.now(TIMEZONE))

    @field_serializer("timestamp")
    def format_timestamp(self, value: datetime) -> str:
        return value.astimezone(TIMEZONE).strftime("%d-%m-%Y %H:%M:%S")


class DownloadStatus(BaseModel):
    status: Status
    message: str = ""
