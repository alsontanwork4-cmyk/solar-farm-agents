import sqlite3

FARM_ID = "FARM-01"
WORKSPACE_ID = "solar-demo"
METER_ID = "GRID-01"
WEATHER_ID = "WX-01"
CONTROLLER_ID = "CTRL-01"


def seed_demo(db: sqlite3.Connection) -> None:
    db.execute("INSERT INTO demo_workspace VALUES (?, 'Solar Operations', 'controlled_demo')", (WORKSPACE_ID,))
    db.executemany("INSERT INTO demo_personas VALUES (?, ?, ?, ?)", [
        ("alice", WORKSPACE_ID, "Operator Alice", "operator"),
        ("bob", WORKSPACE_ID, "Engineer Bob", "engineer"),
    ])
    db.executemany("INSERT INTO agent_roles VALUES (?, ?)", [
        ("farm-manager", "Farm Manager"),
        ("platform-engineer", "Platform Engineer"),
        ("field-ops-manager", "Field Ops Manager"),
    ])
    db.executemany("INSERT INTO demo_grants VALUES (?, ?, 'farm-inspection', ?)", [
        (WORKSPACE_ID, "operator", "farm-topology"),
        (WORKSPACE_ID, "operator", "synthetic-telemetry"),
        (WORKSPACE_ID, "operator", "field-resources"),
        (WORKSPACE_ID, "engineer", "farm-topology"),
        (WORKSPACE_ID, "engineer", "synthetic-telemetry"),
    ])


def seed_farm(db: sqlite3.Connection) -> None:
    def add(
        asset_id, parent_id, kind, label, x, y, width, height,
        *, row_id=None, dc_kw=None, ac_kw=None,
    ):
        db.execute(
            "INSERT INTO assets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (asset_id, parent_id, kind, label, x, y, width, height, row_id, dc_kw, ac_kw),
        )

    add(FARM_ID, None, "farm", "Solar Demo Farm", 0, 0, 260, 192, dc_kw=9984, ac_kw=8000)
    db.execute("""
        INSERT INTO farm_site VALUES (?, 'fixed_tilt', 2.93, 101.64, 12, 180, 'Asia/Kuala_Lumpur')
    """, (FARM_ID,))
    add(METER_ID, FARM_ID, "grid_meter", "Grid export meter", 104, 172, 52, 9)
    add(WEATHER_ID, FARM_ID, "weather_station", "Weather station", 200, 172, 52, 9)
    add(CONTROLLER_ID, FARM_ID, "plant_controller", "Plant controller", 8, 172, 52, 9)

    for block in range(1, 5):
        block_id = f"B{block:02}"
        label = ("Northwest", "Northeast", "Southwest", "Southeast")[block - 1]
        bx = 11 + ((block - 1) % 2) * 130
        by = 11 + ((block - 1) // 2) * 78
        add(block_id, FARM_ID, "block", f"{label} block", bx, by, 108, 69, dc_kw=2496, ac_kw=2000)
        for inverter in range(1, 9):
            inverter_id = f"{block_id}-I{inverter:02}"
            ix = bx + 2 + ((inverter - 1) % 4) * 26.25
            iy = by + 2 + ((inverter - 1) // 4) * 32.5
            add(
                inverter_id, block_id, "inverter", f"Inverter {inverter:02}",
                ix, iy, 25, 31, dc_kw=312, ac_kw=250,
            )
            for mppt in range(1, 11):
                mppt_id = f"{inverter_id}-M{mppt:02}"
                mx = ix + 0.5 + ((mppt - 1) % 2) * 12.25
                my = iy + 0.5 + ((mppt - 1) // 2) * 6
                add(mppt_id, inverter_id, "mppt", f"MPPT {mppt:02}", mx, my, 11.75, 5.75, dc_kw=31.2)
                for string in range(1, 3):
                    string_id = f"{mppt_id}-S{string:02}"
                    sx = mx + 0.25 + (string - 1) * 5.75
                    add(string_id, mppt_id, "string", f"String {string:02}", sx, my + 0.25, 5.5, 5.25, dc_kw=15.6)
                    for panel in range(1, 27):
                        row, column = divmod(panel - 1, 13)
                        add(
                            f"{string_id}-P{panel:02}", string_id, "module", f"Module {panel:02}",
                            sx + 0.15 + column * 0.4, my + 0.5 + row * 2.5, 0.36, 2.25,
                            row_id=f"{mppt_id}-R{row + 1:02}", dc_kw=0.6,
                        )

    db.executemany("INSERT INTO resources VALUES (?, ?, ?)", [
        ("DRONE-01", "drone", "Simulated inspection drone"),
        ("CREW-01", "crew", "Simulated field crew"),
    ])
