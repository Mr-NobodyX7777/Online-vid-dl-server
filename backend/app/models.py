from pydantic import BaseModel, Field, HttpUrl
from typing import Literal, Optional

class DownloadRequest(BaseModel):
    url: HttpUrl
    media_type: Literal["video", "audio"] = "video"
    quality: str = Field(default="best", pattern=r"^(best|2160p|1440p|1080p|720p|480p|360p)$")
    audio_format: Literal["mp3", "m4a", "wav", "flac"] = "mp3"

class DownloadItem(BaseModel):
    id: str
    url: str
    status: str
    progress: float = 0
    speed: Optional[str] = None
    eta: Optional[str] = None
    title: Optional[str] = None
    filepath: Optional[str] = None
    error: Optional[str] = None
