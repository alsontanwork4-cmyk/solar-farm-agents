#!/usr/bin/env bash
set -eu -o pipefail

root="$(git rev-parse --show-toplevel)"
evidence_sha=f3f6cce20fd924e91c48307b390be0f161ffcac4
topology_sha=318d64e45905a981849764f2ccbd08ca3a029f7b
scratch="$root/.scratch/sol28/evaluation"
rebuild="$scratch/rebuilt"
historic="$scratch/sol12-topology-source"
mkdir -p "$rebuild" "$historic" "$scratch/tmp"

git archive "$evidence_sha" docs/evidence/sol10 docs/evidence/sol12 docs/evidence/sol13 \
  docs/evidence/sol14 docs/evidence/sol15 docs/evidence/sol16 backend/farm.py backend/seed.py \
  | tar -x -C "$rebuild"
git archive "$topology_sha" backend | tar -x -C "$historic"

GIT_DIR="$(git rev-parse --absolute-git-dir)"
export GIT_DIR
export GIT_WORK_TREE="$root"
export PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$scratch/tmp"
export PYTHONPATH="$root"
python="$root/.venv/bin/python"

cd "$rebuild"
if "$python" -m evaluation.sol12.recordings > "$scratch/current-sol12-topology.log" 2>&1; then
  printf '%s\n' 'SOL-12 recording writer accepted current topology sources'
else
  "$python" -c 'from pathlib import Path
from evaluation.sol12.recordings import ACCEPTED, git_blob
paths = ("backend/seed.py", "backend/farm.py")
assert [path for path in paths if Path(path).read_bytes() != git_blob(ACCEPTED, path)] == ["backend/farm.py"]'
  printf '%s\n' 'SOL-12 current topology writer stops at its historical farm.py guard'
  cp "$historic/backend/farm.py" "$historic/backend/seed.py" backend/
  PYTHONPATH="$historic:$root" "$python" -m evaluation.sol12.recordings
fi
for issue in 12 13 14 15 16; do
  if [ "$issue" != 12 ]; then
    "$python" -m "evaluation.sol$issue.recordings"
  fi
  "$python" -m "evaluation.sol$issue.scoring"
  for output in recordings scores; do
    name="docs/evidence/sol$issue/$output.v1.json"
    git show "$evidence_sha:$name" | cmp - "$name"
    shasum -a 256 "$name"
  done
done
name=docs/evidence/sol12/recorded-topology.json
git show "$evidence_sha:$name" | cmp - "$name"
shasum -a 256 "$name"
