import json
import os
import subprocess
from dataclasses import asdict
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from time import monotonic

import httpx
import pytest

from backend.api import create_app
from backend.platform_config import PlatformLimits
from tests.test_events import replay, serve
from tests.test_inspection_import import ASSET, JPEG, enable, make_source, packet, stage
from tests.test_inspection_jobs import eventually
from tests.test_persona_dms import dm, path, send
from tests.test_replay import clock

EARLIER = Path("backend/media/inspection_catalog/img_609f2c0739f9660e.jpg")
LATER = Path("backend/media/inspection_catalog/img_14b88cdeb7b30f4c.jpg")


def fixture_clip(destination):
    # Test fixture authoring only. Runtime decoding uses the locked Pillow dependency.
    earlier, later = EARLIER.read_bytes(), LATER.read_bytes()
    subprocess.run([
        "ffmpeg", "-v", "error", "-nostdin", "-f", "image2pipe", "-framerate", "4", "-vcodec", "mjpeg",
        "-i", "pipe:0", "-frames:v", "4", "-vf", "scale=480:320:out_range=limited,format=yuv420p,setsar=1",
        "-f", "yuv4mpegpipe", str(destination),
    ], input=earlier * 2 + later * 2, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True, timeout=10)
    return destination.read_bytes()


def evidence_receipt(client, url, staged, index):
    info = staged["capture"]["frames"][index]
    exact = f"/api/evidence/{info['id']}/content"
    preview = client.get(f"{url}/preview/{info['id']}", params={"revision": staged["revision"]})
    assert preview.status_code == 200 and preview.headers["content-type"] == "image/jpeg"
    assert sha256(preview.content).hexdigest() == info["sha256"]
    return {**info, "preview_sha256": sha256(preview.content).hexdigest(), "exact_url": exact}


@pytest.mark.skipif(os.getenv("SOLAR_SOL23_LIVE") != "1", reason="Opt in to one bounded local CLI Proxy vision run")
def test_live_field_ops_looks_at_only_the_uploaded_selection(tmp_path):
    source_sha = os.environ["SOLAR_SOL23_SOURCE_SHA"]
    assert source_sha == subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, timeout=4).strip()
    if Path("root.env").stat().st_mode & 0o777 != 0o600 or not os.environ.get("OPENAI_API_KEY"):
        pytest.fail("The local CLI Proxy requires a mode-0600 root.env.")
    destination = Path(os.environ["SOLAR_SOL23_RECEIPT"])
    limits = PlatformLimits(root_turns=2, root_tools=1, root_seconds=150, request_seconds=75, inactivity_seconds=55,
                            input_target=20_000, response_reserve=1600)

    still = JPEG.read_bytes()
    video = fixture_clip(tmp_path / "source.y4m")
    modules = [f"{ASSET}-P{i:02d}" for i in range(4, 11)]
    app = create_app(tmp_path / "farm.sqlite", platform_enabled=False, platform_limits=limits)
    with serve(app) as port, httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=12) as client:
        _, still_url = make_source(client, name="Import A", captured_at=None, frames=[
            {"view": "ir_detail", "target_roi": [61, 115, 659, 365], "target_module_ids": modules},
        ])
        tested_still = stage(client, still_url, packet(still))
        pick_still = evidence_receipt(client, still_url, tested_still, 0)
        enable(client, still_url, tested_still)

        _, clip_url = make_source(client, name="Import B", format="y4m", captured_at=None, frames=[
            {"view": "rgb_detail", "target_roi": [41, 77, 439, 243], "target_module_ids": modules, "offset_ms": 750},
            {"view": "rgb_detail", "target_roi": [41, 77, 439, 243], "target_module_ids": modules, "offset_ms": 0},
        ])
        tested_video = stage(client, clip_url, packet(video))
        pick_clip = evidence_receipt(client, clip_url, tested_video, 0)
        unselected = evidence_receipt(client, clip_url, tested_video, 1)
        assert unselected["offset_ms"] == 0 and unselected["sha256"] != pick_clip["sha256"]
        enable(client, clip_url, tested_video)
        retained = tested_video["capture"]["originals"][0]
        assert client.get(f"/api/evidence/{retained['id']}/content").content == video

        picks = [pick_still, pick_clip]
        for pick in picks:
            saved = client.get(pick["exact_url"])
            assert saved.status_code == 200 and saved.headers["cache-control"] == "no-store"
            assert sha256(saved.content).hexdigest() == pick["preview_sha256"] == pick["sha256"]
            assert len(saved.content) == pick["byte_count"]
        assert pick_still["sha256"] == sha256(still).hexdigest()

        selected_ids = [pick["id"] for pick in picks]
        thread = dm(client, "alice", "field_ops_manager")
        before = clock(client)
        wall_started = datetime.now(UTC).isoformat()
        started = monotonic()
        posted = send(client, "alice", thread, "sol23-vision", (
            "Look directly at both selected frames. For each ID, describe one distinctive visible pattern "
            "and where it is in that image. Keep the findings separate and state the limits of this evidence."
        ), asset_id=ASSET, inspection_frame_ids=selected_ids)
        assert posted.status_code == 202, posted.text
        accepted = posted.json()
        params = {"message_ids": accepted["message_id"]}
        def turns():
            return client.get(path(thread), params=params).json()["turns"]

        try:
            found = eventually(turns, lambda rows: rows and rows[0]["task"]["state"] in ("done", "blocked"), seconds=155)
        except AssertionError:
            found = turns()
        elapsed = round(monotonic() - started, 3)
        after = clock(client)
        turn = found[0] if found else None
        runtime = turn["runtime_observed"] if turn else None
        requests = runtime["requests"] if runtime else []
        spent = {
            "reported_tokens": sum(row["usage"]["total_tokens"] for row in requests if row["usage"]),
            "configured_debit_microusd": runtime.get("accounted_microusd") if runtime else None,
            "unconfirmed_debit_microusd": runtime.get("unconfirmed_microusd") if runtime else None,
            "provider_invoice": None, "applied_reasoning_effort": None,
        }
        events = [event for event in replay(port) if event.get("payload", {}).get("message_id") == accepted["message_id"]]
        receipt = {
            "source_sha": source_sha, "wall_started_at": wall_started, "wall_elapsed_seconds": elapsed,
            "configuration": asdict(limits), "config_stamp": limits.config_stamp, "pricing_stamp": limits.pricing_stamp,
            "farm_start": before, "farm_end": after, "accepted": accepted, "request_count": len(requests),
            "source_artifacts": [
                {"input": str(JPEG), "sha256": sha256(still).hexdigest(), "bytes": len(still)},
                {"input": [str(EARLIER), str(LATER)], "input_sha256": [sha256(item.read_bytes()).hexdigest() for item in (EARLIER, LATER)],
                 "artifact": retained, "bytes": len(video), "duration_ms": tested_video["capture"]["video_duration_ms"]},
            ],
            "selection": picks, "unselected_video_frame": unselected, "cost_and_usage": spent, "turn": turn, "sse": events,
        }
        content = json.dumps(receipt, indent=2, ensure_ascii=False) + "\n"
        if os.environ["OPENAI_API_KEY"] in content:
            pytest.fail("The live receipt failed credential redaction.")
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("x") as output:
            output.write(content)

        assert turn and turn["task"]["code"] == "validated", turn["task"] if turn else "No terminal observation"
        tool, = runtime["tools"]
        assert (tool["operation"], tool["status"]) == ("get_selected_frames", "ok")
        assert len(requests) == 2 and [row["image_count"] for row in requests] == [0, 2]
        assert all(row["usage"] and row["response_status"] == "completed" for row in requests)
        assert all(frame_id in turn["reply"]["text"] for frame_id in selected_ids)
        assert requests[-1]["inspection_images"] == [
            {"evidence_id": pick["id"], "sha256": pick["sha256"], "byte_count": pick["byte_count"], "media_type": "image/jpeg"}
            for pick in picks
        ]
        assert before["tick"] == after["tick"] and not after.get("conversation_inference_held")
        assert events and all(event["payload"]["actor_id"] in ("alice", "field_ops_manager") for event in events)
        assert all(event.get("payload", {}).get("message_id") != accepted["message_id"] for event in replay(port, "bob"))
        assert client.get("/api/cases").json()["cases"] == []
        assert client.get("/api/inspection-media/captures").json() == []
