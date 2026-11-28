import hashlib
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class JobPosting:
    """Normalized job from any ATS. posted_at must come from ATS data, never a search snippet."""
    source: str                 # greenhouse / lever / ashby
    token: str                  # ATS board token
    company: str
    native_id: str
    title: str
    location: str               # display location
    url: str                    # original ATS URL
    posted_at: datetime | None
    description: str = ""
    countries: list[str] = field(default_factory=list)
    is_remote: bool = False

    @property
    def job_id(self) -> str:
        return hashlib.sha1(f"{self.source}:{self.token}:{self.native_id}".encode()).hexdigest()[:16]
