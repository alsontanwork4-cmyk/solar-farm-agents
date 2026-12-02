from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from .contracts import Site

START_TICK = 8 * 60 + 30
END_TICK = 24 * 60
TICK_SECONDS = 60
SOLAR_MIDNIGHT = datetime(2026, 12, 2, tzinfo=UTC)
CALIBRATION_MIDNIGHT = SOLAR_MIDNIGHT - timedelta(days=1)
SUNRISE = 6 * 60 + 30
SUNSET = 18 * 60 + 30


def civil_time(site: Site, tick: int, midnight: datetime = SOLAR_MIDNIGHT) -> datetime:
    # Mean solar offset, rounded to one minute. This fixture omits the equation of time.
    solar_offset_minutes = round(site.longitude_deg * 4)
    instant = midnight + timedelta(minutes=tick - solar_offset_minutes)
    return instant.astimezone(ZoneInfo(site.timezone))


def solar_time(tick: int) -> str:
    hours, minutes = divmod(tick % END_TICK, 60)
    return f"{hours:02}:{minutes:02}"
