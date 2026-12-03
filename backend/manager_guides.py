"""Scenario decision guides for the Farm Manager, chosen by the case's Platform playbook in code."""

from .agent_definitions import definitions, skill

# Playbook IDs come from platform_store.choose_playbook. Weather cases need only the general SOUL.md rules.
GUIDES = {
    "soiling": ("visual-survey", "cleaning"),
    "string-mppt": ("visual-survey", "string-mppt"),
    "inverter": ("inverter",),
    "coverage": ("coverage",),
    "weather": (),
}


def decision_guides(playbook: str | None) -> str:
    """Return the guides for a playbook; an unknown or missing playbook gets every guide."""
    if playbook in GUIDES:
        names = GUIDES[playbook]
    else:
        names = tuple(name.removeprefix("decisions/") for name in definitions()["farm_manager"].skills
                      if name.startswith("decisions/"))
    return "\n\n".join(skill("farm_manager", f"decisions/{name}").strip() for name in names)


def case_playbook(db, case_id: str) -> str | None:
    row = db.execute("""
        SELECT p.playbook FROM platform_roots p JOIN case_tasks t ON t.id = p.task_id
        WHERE t.case_id = ? AND p.playbook != 'manager_decision' ORDER BY p.rowid DESC LIMIT 1
    """, (case_id,)).fetchone()
    return row[0] if row else None
