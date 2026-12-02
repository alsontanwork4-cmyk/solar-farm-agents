# Solar Farm Agents

Three AI agents investigate production losses on a simulated utility-scale, grid-exporting solar farm: Farm Manager coordinates decisions, Platform Engineer diagnoses and verifies, and Field Ops Manager inspects evidence and executes authorized simulated work.

The intended stack is a React/TypeScript web app and a Python/FastAPI backend using the OpenAI Agents SDK. Model calls and selected-frame vision are real; farm telemetry, drone flights and maintenance effects are simulated.

## Project documents

- [Project context and solar-farm research](project.md)
- [Three-agent architecture and hackathon v1 scope](architecture.md)
- [Implementation order and architecture coverage](docs/implementation-plan.md)
- [Implementation issues](https://github.com/alsontanwork4-cmyk/solar-farm-agents/issues)
- [Issue tracker conventions](docs/agents/issue-tracker.md)

## Current status

This repository contains specifications and an implementation backlog of **28 issues**, with **45 native dependency links**, in the [Hackathon v1 milestone](https://github.com/alsontanwork4-cmyk/solar-farm-agents/milestone/1). Application code and the architecture's acceptance checks are not implemented or verified by this publication.

Build the dirty-panel investigation-to-recovery loop first, then the panel/string, inverter and weather scenarios. Architecture section H governs v1; its deferred mechanisms and section G's upstream research are not additional v1 requirements. Numerical thresholds, timings and costs remain proposed demo defaults.
