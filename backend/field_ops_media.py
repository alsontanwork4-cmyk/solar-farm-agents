from pathlib import Path
from typing import Literal

from pydantic import BaseModel

FixtureID = Literal["F-017", "F-041"]
FIELD_OPS = "field_ops_manager"
FIELD_OPS_SOURCE = "field-ops-fixtures"
PROOF_ASSET = "B02-I03-M04-S01"
PROOF_CAPTURE_TIME = "2026-12-02T09:00:00+08:00"
FIXTURE_DIRECTORY = Path(__file__).parent / "media" / "field_ops"
MAX_FRAME_BYTES = 150_000


class MissingFrame(Exception):
    pass


class Frame(BaseModel):
    id: str
    modality: Literal["RGB", "IR"]
    media_type: Literal["image/jpeg", "image/png"]
    width_px: int = 480
    height_px: int = 320
    roi: tuple[int, int, int, int] = (0, 0, 480, 320)
    radiometry: None = None


class Fixture(BaseModel):
    id: FixtureID
    asset_id: str = PROOF_ASSET
    source_id: Literal["field-ops-fixtures"] = FIELD_OPS_SOURCE
    captured_at: str = PROOF_CAPTURE_TIME
    capture_view: Literal["overhead"] = "overhead"
    provenance: Literal["synthetic_fixture"] = "synthetic_fixture"
    frames: list[Frame]


def fixture(fixture_id: FixtureID) -> Fixture:
    return Fixture(id=fixture_id, frames=[
        Frame(id=f"{fixture_id}-RGB", modality="RGB", media_type="image/jpeg"),
        Frame(id=f"{fixture_id}-IR", modality="IR", media_type="image/png"),
    ])


FIXTURES = {item.id: item for item in (fixture("F-017"), fixture("F-041"))}


def frame_bytes(frame: Frame) -> bytes:
    suffix, magic = ("jpg", b"\xff\xd8\xff") if frame.media_type == "image/jpeg" else ("png", b"\x89PNG\r\n\x1a\n")
    try:
        with (FIXTURE_DIRECTORY / f"{frame.id}.{suffix}").open("rb") as file:
            data = file.read(MAX_FRAME_BYTES + 1)
    except OSError as exc:
        raise MissingFrame(frame.id) from exc
    if not data.startswith(magic) or len(data) > MAX_FRAME_BYTES:
        raise MissingFrame(frame.id)
    return data
