"""Build the public recording index from audited, immutable evidence files."""

import json
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from subprocess import check_output
from tempfile import TemporaryDirectory

from backend.demo import resolve_inspection_scope
from backend.farm import read_snapshot
from backend.storage import initialize

EVIDENCE = Path("backend/recordings")
DESTINATION = EVIDENCE / "sol12"
ACCEPTED = "cc82523c3c4393c4d7c8d5e08afcb9f21d03d113"
ORIGINAL_PASS = "81161e1f9edc1c969b7c563fe012ad8f6fee6e23"


def digest(data):
    return sha256(data).hexdigest()


def git_blob(revision, path):
    return check_output(["git", "show", f"{revision}:{path}"])


def versions(revision):
    if revision is None:
        return {}
    paths = (
        "backend/agents/farm_manager/soul.md",
        "backend/agents/platform_engineer/soul.md",
        "backend/agents/platform_engineer/inspection.md",
        "backend/agents/field_ops_manager/soul.md",
        "backend/agents/field_ops_manager/inspection.md",
        "backend/playbooks/soiling.md",
        "backend/playbooks/weather.md",
        "backend/playbooks/coverage.md",
        "backend/playbooks/inverter.md",
        "backend/playbooks/string-mppt.md",
        "backend/inspection_jobs_catalog.py",
        "backend/media/inspection_catalog/manifest.json",
        "backend/platform_config.py",
        "backend/solar_day.py",
        "uv.lock",
    )
    return {pinned: digest(git_blob(revision, pinned)) for pinned in (located(revision, path) for path in paths)}


# Agent files moved into per-agent folders; older sealed revisions keep the original paths.
MOVED = {
    "backend/agents/farm_manager/soul.md": "backend/agents/farm_manager/SOUL.md",
    "backend/agents/platform_engineer/soul.md": "backend/agents/platform_engineer/SOUL.md",
    "backend/agents/platform_engineer/inspection.md": "backend/agents/platform_engineer/skills/inspection.md",
    "backend/agents/field_ops_manager/soul.md": "backend/agents/field_ops_manager/SOUL.md",
    "backend/agents/field_ops_manager/inspection.md": "backend/agents/field_ops_manager/skills/inspection.md",
    **{f"backend/playbooks/{name}.md": f"backend/agents/platform_engineer/skills/playbooks/{name}.md"
       for name in ("soiling", "weather", "coverage", "inverter", "string-mppt")},
}


def located(revision, path):
    listed = check_output(["git", "ls-tree", "--name-only", revision, "--", path], text=True).strip()
    return path if listed == path else MOVED.get(path, path)


def link(path, kind, artifact_id=None, provenance=None):
    return {"id": artifact_id or path.name, "kind": kind, "sha256": digest(path.read_bytes()),
            "provenance": provenance or str(path), "path": path.relative_to(EVIDENCE).as_posix()}


def entry(run_id, title, outcome, revision, directory, *, clocks, limitations):
    artifacts = [link(directory / "trace.json.gz", "case_ledger", "case-ledger")]
    if (directory / "sse-events.json").is_file():
        artifacts.append(link(directory / "sse-events.json", "events", "sse-ledger"))
    artifacts.extend(link(image, "image", image.stem) for image in sorted(directory.glob("*.jpg")))
    for name, kind in (("pre-effect-public-history.json.gz", "public_history"), ("sdk-spans.json", "sdk_spans"),
                       ("capture.json", "capture_metadata")):
        if (directory / name).is_file():
            artifacts.append(link(directory / name, kind))
    return {"id": run_id, "title": title, "provider": "cli-proxy", "source_revision": revision, "outcome": outcome,
            "source_versions": {**versions(revision), "clock": clocks}, "limitations": limitations,
            "artifacts": artifacts}


def write_index():
    DESTINATION.mkdir(parents=True, exist_ok=True)
    topology = DESTINATION / "recorded-topology.json"
    paths = ("backend/seed.py", "backend/farm.py")
    assert all(Path(path).read_bytes() == git_blob(ACCEPTED, path) for path in paths)
    with TemporaryDirectory() as directory:
        db = Path(directory) / "topology.sqlite3"
        initialize(db)
        scope = replace(resolve_inspection_scope(db, "alice"), source_ids=frozenset({"farm-topology"}))
        assets = ("FARM-01", "B01", "B02", "B03", "B04")
        snapshots = [read_snapshot(db, scope, asset).model_dump(mode="json") for asset in assets]
    topology.write_text(json.dumps(snapshots, indent=2) + "\n")

    sol10 = EVIDENCE / "sol10"
    historical_limits = [
        "Synthetic physics, generated representative media and demo financial assumptions.",
        "Saved case events are a subset of the original stream. The case ledger is a terminal observation.",
        "The historical agent SDK exported no native spans. Request and tool receipts come from the original public ledger.",
        "The proxy returned model and tier receipts. Actual provider charges and applied reasoning effort are unavailable.",
    ]
    old_clock = "SOL-10 fixed replay, injected browser clock 8×; timestamps as captured"
    runs = [entry("sol10-accepted", "Soiling recovery · accepted SOL-10 run", "Resolved", ACCEPTED,
                  sol10 / "acceptance-95b5861" / "live", clocks=old_clock, limitations=historical_limits)]
    outcomes = (
        ("Closure refused", "Recovered reading; closure citation rejected"),
        ("Context exhausted", "Protected context ended the planning task"),
        ("Context exhausted", "Catalog planning exhausted protected context"),
        ("Waiting", "Initial decision retained its reconsideration timer"),
        ("Failed inspection", "Second survey failed and the case escalated"),
        ("Resolved", "Earlier full-loop recovery"),
    )
    for number, (outcome, title) in enumerate(outcomes, 1):
        revision = ORIGINAL_PASS if number == 6 else None
        limits = historical_limits + ([] if revision else ["Exact working-tree revision was not captured in SOL-10."])
        runs.append(entry(f"sol10-attempt-{number}", f"Earlier attempt {number} · {title}", outcome, revision,
                          sol10 / f"cli-proxy-run-{number}", clocks=old_clock, limitations=limits))
    live = DESTINATION / "live-sdk-diagnosis"
    if (live / "trace.json.gz").is_file():
        metadata = json.loads((live / "capture.json").read_bytes())
        runs.append(entry("sol12-live-diagnosis", "Platform diagnosis · native SDK trace", metadata["outcome"],
                          metadata["source_revision"], live, clocks=metadata["clock"], limitations=[
                              "Bounded capture of the Platform diagnosis only. Manager dispatch was disabled.",
                              "Native SDK spans contain IDs, approved span types and wall timings only.",
                              "Actual provider charges and applied reasoning effort are unavailable.",
                          ]))
    index = {"manifest_version": 1, "topology_path": topology.relative_to(EVIDENCE).as_posix(),
             "topology_sha256": digest(topology.read_bytes()), "runs": runs}
    (DESTINATION / "recordings.v1.json").write_text(json.dumps(index, indent=2) + "\n")


if __name__ == "__main__":
    write_index()
