"""Inventory SOL-14 captures without editing the original recording indexes."""

import json

from evaluation.sol12.recordings import EVIDENCE, digest, link

DESTINATION = EVIDENCE / "sol14"


def main():
    attempts = sorted(DESTINATION.glob("live-attempt-*"))
    if not attempts:
        raise SystemExit("No inverter captures are available.")
    runs = []
    for attempt in attempts:
        metadata = json.loads((attempt / "capture.json").read_bytes())
        artifacts = [
            link(attempt / "trace.json.gz", "case_ledger", "case-ledger"),
            link(attempt / "sse-events.json", "events", "sse-ledger"),
            link(attempt / "sdk-spans.json", "sdk_spans"),
            link(attempt / "capture.json", "capture_metadata"),
            link(attempt / "history.json", "public_history", "public-history"),
        ]
        artifacts.extend(link(photo, "image", photo.stem) for photo in sorted(attempt.glob("*.jpg")))
        topology = attempt / "topology.json"
        number = attempt.name.rsplit("-", 1)[1]
        runs.append({
            "id": f"sol14-attempt-{number}",
            "title": f"Inverter trip attempt {number} · {metadata['outcome']}",
            "provider": "cli-proxy", "source_revision": metadata["source_revision"], "outcome": metadata["outcome"],
            "source_versions": {**metadata["source_versions"], "clock": metadata["clock"]},
            "limitations": [
                "One synthetic inverter with installed instrument readings and comparative local service-panel tests.",
                "The array media inventory has no mapped inverter enclosure view.",
                "Applied provider effort and actual billing are unavailable.",
            ],
            "artifacts": artifacts,
            "topology_path": topology.relative_to(EVIDENCE).as_posix(),
            "topology_sha256": digest(topology.read_bytes()),
        })
    topology = attempts[0] / "topology.json"
    result = {"manifest_version": 1, "runs": runs, "topology_path": topology.relative_to(EVIDENCE).as_posix(),
              "topology_sha256": digest(topology.read_bytes())}
    (DESTINATION / "recordings.v1.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
