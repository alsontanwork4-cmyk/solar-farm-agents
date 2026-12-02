"""Private fixture transitions for simulated inverter work."""

RESET_GRACE_MINUTES = 8
RESET = 'inverter_reset'
COOLING = 'inverter_cooling_service'
COMPONENT = 'inverter_component_repair'
SERVICE_FOR = {'cooling_restriction': COOLING, 'component_defect': COMPONENT}
TRIP_ALARMS = {'Overtemperature trip', 'Conversion protection trip'}


def operating_fault(fixture, effects, asset_id, tick):
    window = next((item for item in fixture.inverter_faults
                   if item.asset_id == asset_id and item.start_tick <= tick < item.end_tick), None)
    if window is None:
        return None, False, False

    actions = {effect.action: effect.tick for effect in effects
               if effect.target_id == asset_id and window.start_tick <= effect.tick <= tick}
    if SERVICE_FOR[window.condition] in actions:
        return None, False, False
    reset = actions.get(RESET)
    tripped = (window.trip and (reset is None or tick >= reset + RESET_GRACE_MINUTES))
    return window.condition, tripped, window.report_normal
