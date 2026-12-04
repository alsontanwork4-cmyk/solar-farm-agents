# Legacy UI archive

These components drove the built-in simulator: cases, the replay clock, Field Ops runs, the portfolio,
recovery verification and file snapshots. Their backend routes were removed when the app switched to the
Solar-Farm platform, so they no longer compile against `frontend/src/api.generated.ts`.

They are kept as reference for porting parts of this UI to the Helio frontend. Nothing here is built,
type-checked or linted: `tsconfig.json` includes only `frontend/src`, Vite builds from `frontend/src/main.tsx`,
and `.oxlintrc.json` ignores this folder. Their stylesheets stay in `frontend/src`.

Imports are left as they were, so each file reads as it did in `frontend/src`. To make the imports resolve
while reading, this folder also holds the versions from commit e924677, the last commit with the simulator, of:

- `api.ts`, `api.generated.ts` and `connectorApi.ts`, the old API client and its generated types.
- `App.tsx`, which shows how the components were mounted.
- Files that are still live in `frontend/src` but lost their simulator parts: `AgentProfilePanel.tsx`,
  `AssetDetails.tsx` (`AssetDetails`), `caseLabels.ts`, `Connectors.tsx`, `FarmHero.tsx` (`FarmHero`),
  `FarmMap.tsx`, `ImportedInspection.tsx`, `platformMap.ts`,
  `SnapshotSetup.tsx` (`SnapshotForm`, `Preview`), `SolarOperations.tsx` and `useWorkspaceEvents.ts`.

The remaining files were moved here unchanged from `frontend/src`.
