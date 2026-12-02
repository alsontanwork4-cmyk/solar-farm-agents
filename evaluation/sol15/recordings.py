"""Inventory SOL-15 without altering earlier recording indexes."""

import json

from evaluation.sol12.recordings import EVIDENCE, digest, link
from evaluation.sol15.scoring import DESTINATION

ARTIFACTS = (
    ("trace.json.gz", "case_ledger", "case-ledger"),
    ("sse-events.json", "events", "sse-ledger"),
    ("sdk-spans.json", "sdk_spans", "sdk-spans"),
    ("capture.json", "capture_metadata", "capture"),
    ("history.json.gz", "public_history", "public-history"),
)


def main():
    attempts = sorted(DESTINATION.glob("live-attempt-*"))
    fallback = EVIDENCE / "sol12" / "recorded-topology.json"
    runs = []
    for attempt in attempts:
        metadata = json.loads((attempt / "capture.json").read_bytes())
        topology = attempt / "topology.json"
        limits = [
            "One authored synthetic cloud episode and installed observation coverage.",
            "Actual provider billing and applied reasoning effort are unavailable.",
        ]
        if not topology.is_file():
            limits.append("Original topology and full raw series are unavailable. The map uses the archived site layout.")
        if metadata.get("capture_problem"):
            limits.append(metadata["capture_problem"])
        number = attempt.name.rsplit("-", 1)[1]
        runs.append({
            "id": f"sol15-attempt-{number}", "title": f"Weather drop attempt {number} · {metadata['outcome']}",
            "provider": "cli-proxy", "source_revision": metadata["source_revision"], "outcome": metadata["outcome"],
            "source_versions": {**metadata["source_versions"], "clock": metadata["clock"]}, "limitations": limits,
            "artifacts": [link(attempt / name, kind, identity) for name, kind, identity in ARTIFACTS
                          if (attempt / name).is_file()],
            **({"topology_path": topology.relative_to(EVIDENCE).as_posix(),
                "topology_sha256": digest(topology.read_bytes())} if topology.is_file() else {}),
        })
    (DESTINATION / "recordings.v1.json").write_text(json.dumps({
        "manifest_version": 1, "topology_path": fallback.relative_to(EVIDENCE).as_posix(),
        "topology_sha256": digest(fallback.read_bytes()), "runs": runs,
    }, indent=2) + "\n")


if __name__ == "__main__":
    main()
