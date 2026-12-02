"""Publish observed CLI Proxy attempts without changing the SOL-12 inventory."""

import json

from evaluation.sol12.recordings import EVIDENCE, digest, link

DESTINATION = EVIDENCE / "sol13"


def main():
    attempts = sorted(DESTINATION.glob("live-attempt-*"))
    if not attempts:
        raise SystemExit("No completed capture directories.")
    runs = []
    for path in attempts:
        metadata = json.loads((path / "capture.json").read_bytes())
        artifacts = [link(path / "trace.json.gz", "case_ledger", "case-ledger"),
                     link(path / "sse-events.json", "events", "sse-ledger"),
                     link(path / "sdk-spans.json", "sdk_spans"), link(path / "capture.json", "capture_metadata")]
        artifacts.extend(link(photo, "image", photo.stem) for photo in sorted(path.glob("*.jpg")))
        attempt = path.name.rsplit("-", 1)[1]
        runs.append({
            "id": f"sol13-attempt-{attempt}", "title": f"String fault attempt {attempt} · {metadata['outcome']}",
            "provider": "cli-proxy", "source_revision": metadata["source_revision"], "outcome": metadata["outcome"],
            "source_versions": {**metadata["source_versions"], "clock": metadata["clock"]},
            "limitations": [
                "One simulated MPPT and generated representative imagery.",
                "The direct connection reading and overview image have separate quality assessments.",
                "Applied provider effort and actual billing are unavailable.",
            ],
            "artifacts": artifacts,
            "topology_path": (path / "topology.json").relative_to(EVIDENCE).as_posix(),
            "topology_sha256": digest((path / "topology.json").read_bytes()),
        })
    topology = attempts[0] / "topology.json"
    result = {"manifest_version": 1, "topology_path": topology.relative_to(EVIDENCE).as_posix(),
              "topology_sha256": digest(topology.read_bytes()), "runs": runs}
    (DESTINATION / "recordings.v1.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
