"""Private authored mapping from physical conditions to neutral image files."""

from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import Literal, get_args

from PIL import Image
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from .field_ops_media import MAX_FRAME_BYTES, MissingFrame
from .inspection_contracts import Box, FrameGeometry, VIEW_NAMES

DIRECTORY = Path(__file__).parent / "media" / "inspection_catalog"
VisualState = Literal[
    "clean", "soiled_light", "soiled_heavy", "partially_cleaned", "hotspot_cell", "hotspot_diode",
    "hotspot_string_uniform", "shading", "glare_inconclusive", "healthy_control",
]


class TemplateFrame(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^img_[a-f0-9]{16}$")
    size: tuple[int, int]
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    target_roi: Box
    reference_roi: Box | None
    visible: tuple[int, ...]
    center_roi: Box

    def geometry(self, name: str, modules: tuple[str, ...]) -> FrameGeometry:
        return FrameGeometry(
            modality="RGB" if name.startswith("rgb_") else "IR",
            width_px=self.size[0], height_px=self.size[1], target_roi=self.target_roi,
            reference_roi=self.reference_roi, target_module_ids=tuple(modules[index - 1] for index in self.visible),
        )

    def read_pixels(self) -> bytes:
        try:
            with (DIRECTORY / f"{self.id}.jpg").open("rb") as file:
                pixels = file.read(MAX_FRAME_BYTES + 1)
            if len(pixels) > MAX_FRAME_BYTES or sha256(pixels).hexdigest() != self.sha256:
                raise ValueError("Image size or content differs from the catalog")
            with Image.open(BytesIO(pixels)) as image:
                if image.format != "JPEG" or image.mode != "RGB" or image.size != self.size:
                    raise ValueError("Image dimensions or encoding differ from the catalog")
                image.load()
        except (OSError, ValueError) as exc:
            raise MissingFrame("Catalog imagery is unavailable.") from exc
        return pixels


class Template(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^set_[a-f0-9]{2}$")
    state: VisualState
    target_position: Literal[0, 1]
    frames: dict[str, TemplateFrame]

    @model_validator(mode="after")
    def check_views(self):
        if set(self.frames) != set(VIEW_NAMES):
            raise ValueError("Each template needs four matched views")
        for extent, visible in (("wide", tuple(range(1, 27))), ("detail", tuple(range(4, 11)))):
            rgb, ir = (self.frames[f"{modality}_{extent}"] for modality in ("rgb", "ir"))
            if rgb.model_dump(exclude={"id", "sha256"}) != ir.model_dump(exclude={"id", "sha256"}):
                raise ValueError("Both modalities must share each scene and crop")
            if rgb.visible != visible or (rgb.reference_roi is None) != (extent == "detail"):
                raise ValueError("Incorrect template footprint coverage")
            rgb.geometry(f"rgb_{extent}", tuple(map(str, range(1, 27))))
            x1, y1, x2, y2 = rgb.center_roi
            left, top, right, bottom = rgb.target_roi
            if not (left <= x1 < x2 <= right and top <= y1 < y2 <= bottom):
                raise ValueError("The local region must lie within the target")
        return self


@lru_cache(maxsize=1)
def catalog() -> tuple[Template, ...]:
    return TypeAdapter(tuple[Template, ...]).validate_json((DIRECTORY / "manifest.json").read_bytes())


def validate_catalog() -> tuple[int, int]:
    templates = catalog()
    states = {(state, side) for state in get_args(VisualState) for side in range(2)}
    if len(templates) != 20 or {(item.state, item.target_position) for item in templates} != states:
        raise ValueError("Catalog must include both geometries for all twenty sets")
    ids, hashes = set(), set()
    for side in range(2):
        group = [item for item in templates if item.target_position == side]
        for item in group:
            for name, frame in item.frames.items():
                if frame.model_dump(exclude={"id", "sha256"}) != group[0].frames[name].model_dump(exclude={"id", "sha256"}):
                    raise ValueError("A template changed geometry within a scene family")
                frame.read_pixels()
                ids.add(f"{frame.id}.jpg")
                hashes.add(frame.sha256)
    files = {path.name for path in DIRECTORY.iterdir() if path.is_file() and path.name != "manifest.json"}
    if len(ids) != 80 or len(hashes) != 80 or len({item.id for item in templates}) != 20 or files != ids:
        raise ValueError("Catalog must reference each of its eighty distinct image files once")
    return len(templates), len(files)
