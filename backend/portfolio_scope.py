"""The report and its explanation share the group's farm source grants."""

SHARED_SOURCES = frozenset({"operations-group", "farm-topology", "synthetic-telemetry"})


def shared_sources_sql(workspace, conversation):
    return f"""NOT EXISTS (
        SELECT 1 FROM conversation_members m
        JOIN demo_personas p ON p.id = m.member_id AND p.workspace_id = m.workspace_id
        WHERE m.workspace_id = {workspace} AND m.conversation_id = {conversation} AND m.kind = 'human'
          AND (SELECT count(*) FROM demo_grants g WHERE g.workspace_id = m.workspace_id
               AND g.role = p.role AND g.task_id = 'farm-inspection'
               AND g.source_id IN ('operations-group', 'farm-topology', 'synthetic-telemetry')) <> 3
    )"""
