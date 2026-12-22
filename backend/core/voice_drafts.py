"""Validate the same review state on save and resume, including local thumbnails."""
from pydantic import BaseModel, Field, NonNegativeInt, PositiveInt, model_validator

from core.voice_assignments import ConfirmedAssignment


class DraftPage(BaseModel):
    page: NonNegativeInt
    thumbnail: str | None = Field(default=None, pattern=r"^data:image/jpeg;base64,[A-Za-z0-9+/]+=*$")
    inferred: bool = False
    turn: int = Field(default=0, ge=-1, le=1)
    skipped: bool = False


class DraftCopy(BaseModel):
    number: PositiveInt
    count: PositiveInt


class DraftGroup(BaseModel):
    name: str
    assignment: ConfirmedAssignment
    pages: list[DraftPage]
    kind: str | None = None
    review: bool = False
    reviewReasons: list[str] = Field(default_factory=list)
    labelHint: str = ""
    detectedInstrument: str | None = None
    reviewed: bool = False
    copySet: NonNegativeInt | None = None
    print_copy: DraftCopy | None = Field(default=None, alias="copy")
    excluded: bool = False


class VoiceReviewDraft(BaseModel):
    source_revision: str
    page_count: PositiveInt
    groups: list[DraftGroup]
    separate_sets: list[NonNegativeInt]

    @model_validator(mode="after")
    def check_pages(self):
        pages = [page.page for group in self.groups for page in group.pages]
        if len(pages) != self.page_count or sorted(pages) != list(range(self.page_count)):
            raise ValueError("Every source page must occur exactly once in the draft")
        return self


def voice_draft_path(pdf_path):
    return pdf_path.parent / ".voice-drafts" / f"{pdf_path.name}.json"


def load_voice_draft(pdf_path, revision):
    try:
        draft = VoiceReviewDraft.model_validate_json(voice_draft_path(pdf_path).read_bytes())
    except (OSError, ValueError):
        return None
    if draft.source_revision == revision:
        return draft.model_dump(exclude_unset=True, by_alias=True)
    return None
