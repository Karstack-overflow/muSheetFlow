"""Non-destructive page layout of a project PDF, used by the voice review and the export."""
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from typing import Literal

import pymupdf as fitz
from PIL import Image, ImageChops
from pydantic import BaseModel, ConfigDict, Field, model_validator

from core.voice_assignments import file_digest


class Margins(BaseModel):
    model_config = ConfigDict(extra="forbid")
    top: float = Field(default=0.0, ge=0, le=90)
    bottom: float = Field(default=0.0, ge=0, le=90)
    left: float = Field(default=0.0, ge=0, le=90)
    right: float = Field(default=0.0, ge=0, le=90)

    @model_validator(mode="after")
    def check_rest(self):
        if self.top + self.bottom > 90 or self.left + self.right > 90:
            raise ValueError("At least a tenth of the sheet must remain")
        return self


class PageRule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rotation: Literal[0, 90, 180, 270] = 0  # Clockwise. All other fields describe the turned sheet.
    landscape_only: bool = False  # Leave upright sheets uncut.
    direction: Literal["none", "horizontal", "vertical"] = "none"
    position: float = Field(default=50.0, ge=5, le=95)
    keep: Literal["both", "first", "second"] = "both"
    margins: Margins = Field(default_factory=Margins)

    @model_validator(mode="after")
    def check_keep(self):
        if self.direction == "none" and self.keep != "both":
            raise ValueError("A single half requires a cut")
        return self

    def regions(self, landscape=True):
        """Fractions of the visible sheet, in reading order. Cut inside the trimmed area."""
        m = self.margins
        x0, y0, x1, y1 = m.left / 100, m.top / 100, 1 - m.right / 100, 1 - m.bottom / 100
        if self.direction == "none" or (self.landscape_only and not landscape):
            return [(x0, y0, x1, y1)]
        if self.direction == "horizontal":
            y = y0 + (y1 - y0) * self.position / 100
            parts = [(x0, y0, x1, y), (x0, y, x1, y1)]
        else:
            x = x0 + (x1 - x0) * self.position / 100
            parts = [(x0, y0, x, y1), (x, y0, x1, y1)]
        return parts if self.keep == "both" else [parts[0 if self.keep == "first" else 1]]


class Preparation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    standard: PageRule = Field(default_factory=PageRule)
    exceptions: dict[int, PageRule] = Field(default_factory=dict)

    def layout(self, doc):
        """Turn the sheets of the in-memory document and list the visible areas on them."""
        if any(index < 0 or index >= len(doc) for index in self.exceptions):
            raise ValueError("An exception refers to a missing page")
        areas = []
        for index in range(len(doc)):
            rule = self.exceptions.get(index, self.standard)
            if rule.rotation:
                doc[index].set_rotation((doc[index].rotation + rule.rotation) % 360)
            landscape = not rule.landscape_only or doc[index].rect.width > doc[index].rect.height
            areas += [(index, box) for box in rule.regions(landscape)]
        return areas

    def saved_form(self):
        """Newer fields only appear when used, so that revisions of saved reviews stay valid."""
        plan = self.model_dump()
        for rule in (plan["standard"], *plan["exceptions"].values()):
            for name in ("rotation", "landscape_only"):
                if not rule[name]:
                    del rule[name]
        return plan

    def cuts(self):
        return any(rule.direction != "none" for rule in (self.standard, *self.exceptions.values()))

    def apply(self, doc):
        """Modify only the in-memory document. Duplicate before cropping either half."""
        layout = self.layout(doc)
        for position in reversed(range(1, len(layout))):
            index = layout[position][0]
            if index == layout[position - 1][0]:
                doc.fullcopy_page(index, to=index)
        for index, (_, box) in enumerate(layout):
            crop_page(doc[index], box)
        return layout


def crop_page(page, box):
    if box == (0, 0, 1, 1):
        return
    # The UI uses displayed coordinates, CropBox uses the unrotated media coordinates.
    x0, y0, x1, y1 = box
    w, h = page.rect.width, page.rect.height
    clip = fitz.Rect(x0 * w, y0 * h, x1 * w, y1 * h) * page.derotation_matrix
    origin = page.cropbox_position
    page.set_cropbox(clip + (origin.x, origin.y, origin.x, origin.y))


def overlay_sheets(doc, rotation=0, without=()):
    """Lay all sheets on top of each other, to see where notes come close to the margins.

    Margins are fractions of each sheet, so sheets of other sizes are stretched to the first one."""
    overlay = None
    for page in doc:
        if page.number in without:
            continue
        page.set_rotation((page.rotation + rotation) % 360)
        scale = 1100 / max(page.rect.width, page.rect.height)
        pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csGRAY, alpha=False, annots=False)
        sheet = Image.frombytes("L", (pixmap.width, pixmap.height), pixmap.samples)
        overlay = sheet if overlay is None else ImageChops.darker(overlay, sheet.resize(overlay.size))
    return overlay


def preparation_path(pdf_path: Path):
    return pdf_path.parent / ".pdf-preparations" / f"{pdf_path.name}.json"


@dataclass(frozen=True)
class ReviewSource:
    digest: str
    plan: Preparation

    @property
    def revision(self):
        # Existing unprepared reviews continue to use the original file digest.
        if self.plan == Preparation():
            return self.digest
        layout = json.dumps(self.plan.saved_form(), sort_keys=True)
        return sha256((self.digest + layout).encode()).hexdigest()

    @classmethod
    def load(cls, path):
        digest = file_digest(path)
        try:
            saved = json.loads(preparation_path(path).read_bytes())
        except FileNotFoundError:
            return cls(digest, Preparation())
        if saved["digest"] != digest:
            return cls(digest, Preparation())
        return cls(digest, Preparation.model_validate(saved["plan"]))


class StaleReview(ValueError):
    """The uploaded PDF or its page layout changed during the review."""
