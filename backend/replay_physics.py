from dataclasses import dataclass
from datetime import datetime
from hashlib import blake2b
from math import cos, exp, log, pi, prod, radians, sin, sqrt
from threading import Lock

from .contracts import Site
from .inverter_physics import operating_fault
from .replay_fixture import ReplayFixture
from .solar_day import SOLAR_MIDNIGHT, START_TICK, SUNRISE, SUNSET, TICK_SECONDS, minute_of_day, solar_date
CLEAR_POA = 900
COLLECTION_EFFICIENCY = 0.98
AUXILIARY_KW = 12
HOURS_PER_TICK = TICK_SECONDS / 3600


@dataclass(frozen=True)
class Inverter:
    asset_id: str
    block_id: str
    side: str
    dc_kw: float
    ac_kw: float


@dataclass(frozen=True)
class Weather:
    poa: float
    ambient: float
    module: float
    wind: float


@dataclass(frozen=True)
class StringInput:
    asset_id: str
    inverter_id: str
    dc_kw: float


@dataclass(frozen=True)
class CleaningEffect:
    asset_id: str
    tick: int
    fraction: float


@dataclass(frozen=True)
class RepairEffect:
    action: str
    target_id: str
    tick: int


@dataclass(frozen=True)
class SensorCalibration:
    channel: str
    tick: int
    corrected: bool


@dataclass(frozen=True)
class ElectricalReading:
    dc_kw: float
    operating_dc_kw: float
    module_c: float
    ac_kw: float
    interval_kwh: float
    energy_kwh: float
    temperature_c: float
    state: str
    alarm: str


@dataclass(frozen=True)
class Minute:
    inverters: dict[str, ElectricalReading]
    grid_kw: float
    grid_interval_kwh: float
    grid_energy_kwh: float
    export_limit_kw: float
    curtailed: bool
    weather: dict[str, Weather]
    string_factors: dict[str, float]
    effective_nameplate: dict[str, float]


def normal(seed: int, tick: int, channel: str) -> float:
    """A stable Gaussian draw keyed by device/channel and minute."""
    key = f"{seed}:{tick}:{channel}".encode()
    draw = blake2b(key, digest_size=16).digest()
    u = (int.from_bytes(draw[:7]) + 0.5) / 2**56
    v = (int.from_bytes(draw[8:15]) + 0.5) / 2**56
    return sqrt(-2 * log(u)) * cos(2 * pi * v)


def daylight(tick: int) -> float:
    minute = minute_of_day(tick)
    if SUNRISE < minute < SUNSET:
        return sin(pi * (minute - SUNRISE) / (SUNSET - SUNRISE))
    return 0.0



def horizontal_irradiance(site: Site, tick: int, poa: float, midnight: datetime) -> float:
    if poa == 0:
        return 0.0
    day = solar_date(tick, midnight).timetuple().tm_yday
    declination = 23.44 * sin(2 * pi * (284 + day) / 365)
    sin_elevation = cos(radians(site.latitude_deg - declination)) * daylight(tick)
    cos_elevation = sqrt(1 - sin_elevation**2)
    azimuth = 90 + 180 * (minute_of_day(tick) - SUNRISE) / (SUNSET - SUNRISE)
    tilt = radians(site.tilt_deg)
    incidence = sin_elevation * cos(tilt) + (
        cos_elevation * sin(tilt) * cos(radians(azimuth - site.azimuth_deg))
    )
    # Transpose a fixed 75% beam fraction by incidence and isotropic diffuse by sky view.
    beam = 0.75 * poa * sin_elevation / max(0.12, incidence)
    diffuse = 0.25 * poa / ((1 + cos(tilt)) / 2)
    return beam + diffuse


def plane_multiplier(site, plane, tick, midnight):
    """Project nominal plane irradiance to another documented mounting plane."""
    if plane is None:
        return 1.0
    mounted = site.model_copy(update=plane.model_dump())
    return horizontal_irradiance(site, tick, 1, midnight) / horizontal_irradiance(mounted, tick, 1, midnight)


class HealthyReplay:
    """Computes sequential physics privately from immutable fixture inputs."""

    def __init__(
        self, site: Site, inverters: tuple[Inverter, ...], fixture: ReplayFixture,
        start_tick: int = START_TICK, midnight: datetime = SOLAR_MIDNIGHT,
        *, changed_strings: tuple[StringInput, ...] = (), isolations: tuple[tuple[str, int, int], ...] = (),
        cleaning: tuple[CleaningEffect, ...] = (), repairs: tuple[RepairEffect, ...] = (),
        sensor_calibrations: tuple[SensorCalibration, ...] = (),
    ):
        self.site = site
        self.inverters = inverters
        self.fixture = fixture
        self.start_tick = start_tick
        self.midnight = midnight
        self.changed_strings = {item.asset_id: item for item in changed_strings}
        self.string_windows = {}
        for window in fixture.string_windows:
            self.string_windows.setdefault(window.asset_id, []).append(window)
        self.isolations = isolations
        self.repairs = repairs
        self.sensor_calibrations = sensor_calibrations
        self.cleaning: dict[str, list[CleaningEffect]] = {}
        for effect in cleaning:
            self.cleaning.setdefault(effect.asset_id, []).append(effect)
        self._export_capacity = sum(inverter.ac_kw for inverter in inverters)
        self._lock = Lock()
        self._minutes: list[Minute] = []

    def minute(self, tick: int) -> Minute:
        with self._lock:
            while self.start_tick + len(self._minutes) <= tick:
                previous = self._minutes[-1] if self._minutes else None
                self._minutes.append(self._generate(self.start_tick + len(self._minutes), previous))
            return self._minutes[tick - self.start_tick]

    def _weather(self, tick: int, side: str) -> Weather:
        sun = daylight(tick)
        offset = -5 if side == "west" else 5
        cloud = 1.0
        if self.fixture.clouds:
            minute = minute_of_day(tick)
            for center, width, depth in ((615, 17, 0.35), (674, 12, 0.17), (920, 25, 0.4)):
                intensity = depth * (1 + 0.12 * normal(self.fixture.seed, tick - minute + center, side))
                cloud -= intensity * exp(-0.5 * ((minute - center - offset) / width)**2)
        cloud *= min(
            (window.poa_fraction for window in self.fixture.cloud_windows if window.start_tick <= tick < window.end_tick),
            default=1,
        )
        poa = CLEAR_POA * sun * max(0.15, min(1, cloud))
        ambient = 24 + 8 * sun
        wind = 2.0 + 0.45 * cos(2 * pi * tick / 720) + 0.15 * normal(self.fixture.seed, tick, f"{side}:wind")
        module = ambient + 18 * poa / CLEAR_POA / (1 + 0.12 * wind)
        return Weather(poa=poa, ambient=ambient, module=module, wind=wind)

    def weather_readings(self, tick: int) -> dict[str, float]:
        minute = self.minute(tick)
        east, west = minute.weather["east"], minute.weather["west"]

        def reference(poa, sensor, channel):
            draw = normal(self.fixture.seed, tick, channel)
            corrected = any(effect.channel == channel and effect.tick <= tick and effect.corrected
                            for effect in self.sensor_calibrations)
            return max(0, poa * (1 + (0 if corrected else sensor.bias) + sensor.noise * draw))

        poa_mean = (east.poa + west.poa) / 2
        ghi = horizontal_irradiance(self.site, tick, poa_mean, self.midnight)
        rain = max(0.0, 0.14 * (1 - abs(minute_of_day(tick) - 920) / 16)) if self.fixture.clouds else 0.0
        return {
            "poa_east": reference(east.poa * plane_multiplier(self.site, self.fixture.poa_east_plane, tick, self.midnight),
                                  self.fixture.poa_east, "poa_east"),
            "poa_west": reference(west.poa * plane_multiplier(self.site, self.fixture.poa_west_plane, tick, self.midnight),
                                  self.fixture.poa_west, "poa_west"),
            "ghi": reference(ghi, self.fixture.ghi, "ghi"),
            "ambient_temperature": east.ambient,
            "module_temperature": (east.module + west.module) / 2,
            "wind": (east.wind + west.wind) / 2,
            "rain": rain,
        }

    def string_window(self, tick, asset_id):
        return max((window for window in self.string_windows.get(asset_id, ())
                    if window.start_tick <= tick < window.end_tick), key=lambda window: window.start_tick, default=None)

    def string_baseline(self, tick, asset_id):
        window = self.string_window(tick, asset_id)
        transmission, health, insulation = (
            (window.transmission, window.health, window.insulation_mohm) if window
            else (self.fixture.transmission, self.fixture.health, 180.0)
        )
        for effect in self.cleaning.get(asset_id, ()):
            if effect.tick <= tick and self.string_window(effect.tick, asset_id) == window:
                transmission += max(0, 0.995 - transmission) * effect.fraction
        if window and window.defects:
            health *= prod(defect.current_fraction for defect in self.active_defects(tick, asset_id))
        return transmission, health, insulation

    def active_defects(self, tick, circuit):
        window = self.string_window(tick, circuit)
        if not window:
            return ()
        actions = {"connector": "connector_repair", "module": "module_replace"}
        return tuple(defect for defect in window.defects if not any(
            effect.action == actions[defect.kind] and effect.target_id == defect.target_id
            and window.start_tick <= effect.tick <= tick for effect in self.repairs
        ))

    def collar_gap(self, tick, circuit):
        return max((item.collar_gap_mm for item in self.active_defects(tick, circuit)
                    if item.kind == "connector" and item.target_id == circuit), default=0.0)

    def module_current_fraction(self, tick, circuit, module):
        return prod((item.module_test_fraction if item.module_test_fraction is not None else item.current_fraction)
                    for item in self.active_defects(tick, circuit)
                    if item.kind == "module" and item.target_id == module)

    def string_operating_point(self, tick, inverter_id, strings):
        minute = self.minute(tick)
        inverter = minute.inverters[inverter_id]
        voltage = 676 * (1 - 0.0025 * (inverter.module_c - 25)) if inverter.operating_dc_kw else 0.0
        baseline = self.fixture.transmission * self.fixture.health
        effective_nameplate = minute.effective_nameplate[inverter_id]
        currents = {
            string_id: (1000 * inverter.operating_dc_kw * dc_kw * minute.string_factors.get(string_id, baseline)
                        / (effective_nameplate * voltage) if voltage and effective_nameplate else 0.0)
            for string_id, dc_kw in strings
        }
        return voltage, currents

    def mppt_readings(self, tick, asset_id, inverter_id, strings):
        voltage, currents = self.string_operating_point(tick, inverter_id, strings)
        return voltage, self._power_reading(tick, f"{asset_id}:current", sum(currents.values()))

    def clamp_reading(self, tick, asset_id, amps):
        return self._power_reading(tick, f"{asset_id}:clamp", amps)

    def _power_reading(self, tick: int, channel: str, value: float) -> float:
        return max(0.0, value * (1 + self.fixture.power_noise * normal(self.fixture.seed, tick, channel)))

    def _generate(self, tick: int, previous: Minute | None) -> Minute:
        weather = {side: self._weather(tick, side) for side in ("east", "west")}
        temperature = {side: 1 - 0.0035 * (w.module - 25) for side, w in weather.items()}
        windows = {
            window.asset_id: window for window in self.fixture.inverter_windows
            if window.start_tick <= tick < window.end_tick
        }
        baseline = self.fixture.transmission * self.fixture.health
        string_factors = {}
        for string_id in self.changed_strings:
            transmission, health, _ = self.string_baseline(tick, string_id)
            string_factors[string_id] = transmission * health
        for string_id, starts, due in self.isolations:
            if starts <= tick < due and string_id in self.changed_strings:
                string_factors[string_id] = 0.0
        effective_nameplate = {i.asset_id: i.dc_kw * baseline for i in self.inverters}
        for string_id, factor in string_factors.items():
            string = self.changed_strings[string_id]
            effective_nameplate[string.inverter_id] += string.dc_kw * (factor - baseline)
        available = {
            i.asset_id: effective_nameplate[i.asset_id] * weather[i.side].poa / 1000 * temperature[i.side]
            for i in self.inverters
        }
        for asset_id, window in windows.items():
            if asset_id in available:
                available[asset_id] *= 0 if window.tripped else window.output_fraction
        faults = {i.asset_id: operating_fault(self.fixture, self.repairs, i.asset_id, tick)
                  for i in self.inverters} if self.fixture.inverter_faults else {}
        isolation = {asset for asset, starts, due in self.isolations if starts <= tick < due}
        for id, (condition, tripped, _) in faults.items():
            if tripped:
                available[id] = 0
            elif condition:
                available[id] *= 0.55 if condition == 'cooling_restriction' else 0.65
        for id in isolation.intersection(available):
            available[id] = 0
        efficiency = {id: 0.96 + 0.02 * min(1, dc / 150) for id, dc in available.items()}
        unconstrained = {id: dc * efficiency[id] for id, dc in available.items()}
        inverter_capped = {i.asset_id: min(i.ac_kw, unconstrained[i.asset_id]) for i in self.inverters}
        plant_ac = sum(inverter_capped.values())
        limit = min(
            (window.limit_kw for window in self.fixture.export_limits if window.start_tick <= tick < window.end_tick),
            default=self._export_capacity,
        )
        limit = min(limit, self._export_capacity)
        capped_ac = min(plant_ac, (limit + AUXILIARY_KW) / COLLECTION_EFFICIENCY)
        curtailed = capped_ac < plant_ac
        dispatch = capped_ac / plant_ac if plant_ac else 1.0

        inverters = {}
        for i in self.inverters:
            id = i.asset_id
            ac = inverter_capped[id] * dispatch
            dc = ac / efficiency[id]
            metered_ac = self._power_reading(tick, f"{id}:ac", ac)
            interval = metered_ac * HOURS_PER_TICK if previous else 0.0
            state = "Operating"
            alarm = 'None reported'
            condition, tripped, report_normal = faults.get(id, (None, False, False))
            if id in isolation:
                state = 'Service isolation'
            elif tripped:
                state = 'Tripped'
                alarm = 'Overtemperature trip' if condition == 'cooling_restriction' else 'Conversion protection trip'
            elif condition and not report_normal:
                state = 'Derating'
                alarm = 'Thermal limit active' if condition == 'cooling_restriction' else 'Conversion limit active'
            elif condition and report_normal:
                state = 'Normal'
            elif id in windows and windows[id].tripped:
                alarm = 'Trip'
                state = "Tripped"
            elif ac == 0:
                state = "Standby"
            elif curtailed:
                state = "Curtailed"
            elif unconstrained[id] > i.ac_kw:
                state = "Clipping"
            inverters[id] = ElectricalReading(
                dc_kw=self._power_reading(tick, f"{id}:dc", dc),
                operating_dc_kw=dc,
                module_c=weather[i.side].module,
                ac_kw=metered_ac,
                interval_kwh=interval,
                energy_kwh=interval + (previous.inverters[id].energy_kwh if previous else 0.0),
                temperature_c=weather[i.side].ambient + 12 * ac / i.ac_kw + (38 if condition == 'cooling_restriction' else 0),
                state=state,
                alarm=alarm,
            )

        net = max(0.0, capped_ac * COLLECTION_EFFICIENCY - AUXILIARY_KW)
        grid_kw = self._power_reading(tick, "grid-meter:export", net)
        grid_interval = grid_kw * HOURS_PER_TICK if previous else 0.0
        return Minute(
            inverters=inverters,
            grid_kw=grid_kw,
            grid_interval_kwh=grid_interval,
            grid_energy_kwh=grid_interval + (previous.grid_energy_kwh if previous else 0.0),
            export_limit_kw=limit,
            curtailed=curtailed,
            weather=weather,
            string_factors=string_factors,
            effective_nameplate=effective_nameplate,
        )
