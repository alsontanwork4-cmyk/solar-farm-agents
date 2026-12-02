"""Published synthetic checks, independent of the fixture's hidden conditions."""

from .recovery_contracts import RecoveryComponentProtocol

CALIBRATION = 'inverter-same-block-peer-v1'
AIRFLOW = 'inverter-airflow'
CONVERSION = 'inverter-conversion-self-test'
RESET_SCREEN = 'inverter-return-screen'
INVERTER_UNITS = dict.fromkeys(
    ('inverter_reset', 'inverter_cooling_service', 'inverter_component_repair'), 'inverter',
)
PROTOCOLS = {
    action: RecoveryComponentProtocol(check=check, unit='ratio', lower=.90, upper=1.10)
    for action, check in zip(INVERTER_UNITS, (RESET_SCREEN, AIRFLOW, CONVERSION), strict=True)
}
