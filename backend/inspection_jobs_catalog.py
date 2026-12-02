from .inspection_jobs_contracts import InspectionQuote
from .inverter_protocol import INVERTER_UNITS
from .seed import WEATHER_ID
from .sensor_observations import TARGETS

CLEANING_UNITS = {'cleaning_test_section': 'mppt', 'cleaning_block': 'block'}
ELECTRICAL_UNITS = {'connector_repair': 'string', 'module_replace': 'module'}
REPAIR_UNITS = {**ELECTRICAL_UNITS, **INVERTER_UNITS}
SENSOR_RECALIBRATE = 'sensor_recalibrate'
RESTORATION_UNITS = {**CLEANING_UNITS, **REPAIR_UNITS, SENSOR_RECALIBRATE: 'irradiance_channel'}


def quote(action, label, unit, minutes, usd, resource, observes, limitations, *, isolation=False):
    return InspectionQuote(
        inspection_type=action, label=label, target_unit=unit, farm_minutes=minutes, cost_usd=usd,
        resource=resource, observes=observes, limitations=limitations, isolation=isolation,
    )


CATALOG = {item.inspection_type: item for item in (
    quote('drone_rgb', 'Drone RGB', 'One block survey', 25, 80, 'drone',
          'Surface deposits, shade and visible damage.', 'Sampled views cannot prove internal or electrical condition.'),
    quote('drone_thermal', 'Drone thermal', 'One block survey', 30, 120, 'drone',
          'Operating thermal patterns with matching RGB context.', 'Irradiance, wind, reflection and load can confound thermal patterns.'),
    quote('ground_visual', 'Ground visual', 'One array section or inverter', 20, 60, 'crew',
          'Visible deposits, shade and surface damage on representative modules.',
          'Coverage is limited to the mapped sample. Inverter cooling and connections require separate evidence.'),
    quote('string_current_clamp', 'String-current clamp', 'One MPPT’s two strings', 30, 80, 'crew',
          'String current imbalance under a common operating point.', 'Current imbalance does not identify a unique component cause.'),
    quote('iv_curve_test', 'I–V curve test', 'One string', 45, 140, 'crew',
          'Isolated current-voltage sweep and maximum-power summary.', 'I–V shape alone may leave the cause ambiguous.', isolation=True),
    quote('insulation_test', 'Insulation test', 'One isolated string circuit', 60, 180, 'crew',
          'Insulation resistance at a simulated test voltage.', 'The test does not exclude unrelated power-loss causes.', isolation=True),
    quote('sensor_check', 'Sensor check', 'One weather station or reference', 30, 80, 'crew',
          'Station readings compared with an independent portable reference.', 'Reference and spatial differences add uncertainty. This check does not recalibrate.'),
    quote(SENSOR_RECALIBRATE, 'Sensor recalibration', 'One irradiance channel', 45, 120, 'crew',
          'Correct the reported measurements of the confirmed channel.',
          'The shared crew services one instrument. Generated energy and grid export are unchanged.'),
    quote('connector_repair', 'Connector repair', 'One confirmed string connection', 60, 180, 'crew',
          'Restore the assigned connection and check its seating.', 'Other connection and module faults remain.', isolation=True),
    quote('module_replace', 'Module replacement', 'One tested module', 90, 280, 'crew',
          'Replace the assigned module and check its electrical response.', 'Other module or circuit faults remain.', isolation=True),
    quote('inverter_reset', 'Inverter reset', 'One inverter', 15, 50, 'crew',
          'Clear the simulated protection latch.', 'Underlying loss remains and the trip can recur.', isolation=True),
    quote('inverter_cooling_service', 'Inverter cooling service', 'One inverter', 90, 250, 'crew',
          'Restore restricted cooling airflow.', 'Unrelated conversion or circuit faults remain.', isolation=True),
    quote('inverter_component_repair', 'Inverter component repair', 'One inverter', 180, 900, 'crew',
          'Restore the tested internal conversion component.', 'Unrelated cooling or circuit faults remain.', isolation=True),
    quote('cleaning_test_section', 'Cleaning test section', 'One MPPT footprint', 45, 120, 'crew',
          'Simulated deposit removal on the assigned MPPT.', 'Verification applies only to the tested input.'),
    quote('cleaning_block', 'Cleaning block', 'One block', 240, 1000, 'crew',
          'Simulated deposit removal on the assigned block.', 'Cleaning does not repair electrical faults.'),
)}


def options_for(db, case):
    from .inverter_replay import inverter_case

    if inverter_case(db, case):
        yield 'ground_visual', case.asset_id
        return
    rows = db.execute('''
        WITH RECURSIVE lineage(id, kind, parent_id) AS (
            SELECT id, kind, parent_id FROM assets WHERE id = ?
            UNION ALL SELECT a.id, a.kind, a.parent_id FROM assets a JOIN lineage l ON a.id = l.parent_id
        ), descendants(id, kind) AS (
            SELECT id, kind FROM assets WHERE id = ? AND kind IN ('block', 'inverter', 'mppt', 'string')
            UNION ALL SELECT a.id, a.kind FROM assets a JOIN descendants d ON a.parent_id = d.id
            WHERE a.kind IN ('inverter', 'mppt', 'string')
        )
        SELECT id, kind FROM lineage WHERE kind IN ('block', 'inverter', 'mppt', 'string')
        UNION SELECT id, kind FROM descendants ORDER BY id
    ''', (case.asset_id, case.asset_id)).fetchall()
    by_kind = {'block': ('drone_rgb', 'drone_thermal'), 'inverter': ('ground_visual',),
               'mppt': ('ground_visual', 'string_current_clamp'), 'string': ('iv_curve_test', 'insulation_test')}
    yield from ((action, row['id']) for row in rows for action in by_kind[row['kind']])
    if db.execute("SELECT kind FROM assets WHERE id = ?", (case.asset_id,)).fetchone()[0] == "mppt":
        yield from (('ground_visual', row['id']) for row in rows if row['kind'] == 'string')
    if case.category in ('weather', 'reference') or case.asset_id == WEATHER_ID:
        yield from (('sensor_check', target) for target in (WEATHER_ID, *TARGETS))


def cleaning_options(db, case):
    from .inverter_replay import inverter_case

    if case.category != 'equipment' or inverter_case(db, case):
        return
    units = db.execute("""
        WITH RECURSIVE scope(id, kind) AS (
            SELECT id, kind FROM assets WHERE id = ? AND kind IN ('block', 'inverter', 'mppt')
            UNION ALL SELECT a.id, a.kind FROM assets a JOIN scope s ON a.parent_id = s.id
            WHERE a.kind IN ('inverter', 'mppt')
        ) SELECT id, kind FROM scope WHERE kind IN ('block', 'mppt') ORDER BY id
    """, (case.asset_id,))
    yield from (('cleaning_block' if row['kind'] == 'block' else 'cleaning_test_section', row['id']) for row in units)
