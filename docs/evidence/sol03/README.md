# SOL-03 browser evidence

- [Running desktop capture](running.png) shows live inverter AC, independently metered export, separate POA East, POA West and horizontal GHI traces, and a gap in the west trace. The clock reads 08:42 solar and 09:55 MYT with 862.2 kWh metered since Start.
- [Paused mobile capture](paused-mobile.png) shows the same farm minute at a 390 px viewport. Document width was 390 px. Resume and Reset remained available. Using those controls in Orca returned the replay to ready at 08:30 with zero accumulated energy. The browser console reported no errors during the walkthrough.

The Chromium browser test also closes the active page during the run, observes two committed backend minutes with no page open, and reopens the inspector. It checks that the stale west readings leave a break in the plotted path. See the [public test record](../../../progress.txt).
