# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Presentation model for automotive trip telemetry shown by orcUi."""

from __future__ import annotations

from dataclasses import dataclass

from messaging.contracts.automotive import TripStateData

MILES_PER_METRE = 0.000621371192237334
MPH_PER_MPS = 2.2369362920544
GALLONS_PER_CUBIC_METRE = 264.1720523581484


@dataclass(frozen=True, slots=True)
class TripPresentationState:
    """! @brief Trip telemetry converted into driver-facing units."""

    status: str = "idle"
    distance_miles: float = 0.0
    elapsed_s: float = 0.0
    moving_s: float = 0.0
    stopped_s: float = 0.0
    average_speed_mph: float | None = None
    maximum_speed_mph: float | None = None
    fuel_used_gallons: float | None = None
    economy_mpg: float | None = None
    instantaneous_economy_mpg: float | None = None
    estimated_range_miles: float | None = None
    boost_time_s: float = 0.0
    boost_distance_miles: float = 0.0
    boost_fuel_gallons: float = 0.0
    boost_fuel_percent: float | None = None
    peak_boost_psi: float | None = None
    high_load_fuel_gallons: float = 0.0
    high_load_fuel_percent: float | None = None


class TripPresenter:
    """! @brief Convert the SI-normalized trip contract for cockpit display."""

    @staticmethod
    def present(state: TripStateData) -> TripPresentationState:
        """! @brief Convert normalized trip measurements into the presentation's display units.
        @param state Current TripStateData snapshot.
        @return Trip display snapshot with converted distance, speed, and fuel measurements.
        """
        economy_mpg = None
        if (
            state.average_fuel_consumption_m3_per_m is not None
            and state.average_fuel_consumption_m3_per_m > 0.0
        ):
            gallons_per_mile = (
                state.average_fuel_consumption_m3_per_m * GALLONS_PER_CUBIC_METRE / MILES_PER_METRE
            )
            if gallons_per_mile > 0.0:
                economy_mpg = 1.0 / gallons_per_mile

        instantaneous_economy_mpg = None
        if (
            state.instantaneous_fuel_consumption_m3_per_m is not None
            and state.instantaneous_fuel_consumption_m3_per_m > 0.0
        ):
            gallons_per_mile = (
                state.instantaneous_fuel_consumption_m3_per_m
                * GALLONS_PER_CUBIC_METRE
                / MILES_PER_METRE
            )
            if gallons_per_mile > 0.0:
                instantaneous_economy_mpg = 1.0 / gallons_per_mile

        boost_fuel_percent = None
        high_load_fuel_percent = None
        if state.fuel_used_m3 is not None and state.fuel_used_m3 > 0.0:
            boost_fuel_percent = state.boost_fuel_used_m3 / state.fuel_used_m3 * 100.0
            high_load_fuel_percent = state.high_load_fuel_used_m3 / state.fuel_used_m3 * 100.0

        return TripPresentationState(
            status=state.status,
            distance_miles=state.distance_m * MILES_PER_METRE,
            elapsed_s=state.elapsed_s,
            moving_s=state.moving_s,
            stopped_s=state.stopped_s,
            average_speed_mph=(
                None if state.average_speed_m_s is None else state.average_speed_m_s * MPH_PER_MPS
            ),
            maximum_speed_mph=(
                None if state.maximum_speed_m_s is None else state.maximum_speed_m_s * MPH_PER_MPS
            ),
            fuel_used_gallons=(
                None if state.fuel_used_m3 is None else state.fuel_used_m3 * GALLONS_PER_CUBIC_METRE
            ),
            economy_mpg=economy_mpg,
            instantaneous_economy_mpg=instantaneous_economy_mpg,
            estimated_range_miles=(
                None
                if state.estimated_range_m is None
                else state.estimated_range_m * MILES_PER_METRE
            ),
            boost_time_s=state.boost_time_s,
            boost_distance_miles=state.boost_distance_m * MILES_PER_METRE,
            boost_fuel_gallons=state.boost_fuel_used_m3 * GALLONS_PER_CUBIC_METRE,
            boost_fuel_percent=boost_fuel_percent,
            high_load_fuel_gallons=state.high_load_fuel_used_m3 * GALLONS_PER_CUBIC_METRE,
            high_load_fuel_percent=high_load_fuel_percent,
            peak_boost_psi=(
                None
                if state.peak_boost_pa is None
                else state.peak_boost_pa * 0.00014503773773020923
            ),
        )
