# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

import argparse
import sys
import time

from common.units.conversions import (
    kelvin_to_fahrenheit,
    kilograms_per_second_to_grams_per_second,
    meters_per_second_to_miles_per_hour,
    pascals_to_kilopascals,
    pascals_to_psi,
    radians_per_second_to_rpm,
)
from controllers.automotive.obd2 import Elm327ObdAdapter, Obd2Manager
from hardware_io.automotive.elm327 import Elm327Device
from protocols.obd2 import Obd2CommandError, Obd2ConnectionError


def fmt_float(value: float | None, precision: int = 1) -> str:
    if value is None:
        return "None"

    return f"{value:.{precision}f}"


def fmt_percent(value: float | None) -> str:
    return fmt_float(value * 100 if value is not None else None)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Read live OBD-II telemetry.")
    parser.add_argument("--port", default="/dev/rfcomm0")
    parser.add_argument("--baud", type=int, default=38400)
    parser.add_argument(
        "--rate",
        type=float,
        default=0.5,
        help="Delay in seconds between complete vehicle-state polls",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    device = Elm327Device(port=args.port, baud=args.baud)
    adapter = Elm327ObdAdapter(device)
    manager = Obd2Manager(adapter)

    try:
        manager.connect()
    except Obd2ConnectionError as ex:
        print(f"ERROR: {ex}", file=sys.stderr)
        return 1

    try:
        while True:
            try:
                state = manager.read_state()
            except Obd2CommandError as ex:
                print(f"WARNING: {ex}", file=sys.stderr)
                time.sleep(args.rate)
                continue

            print(
                f"{state.timestamp.strftime('%H:%M:%S')} | "
                f"RPM={fmt_float(radians_per_second_to_rpm(state.engine_speed_rad_s), 0)} | "
                f"Speed={fmt_float(meters_per_second_to_miles_per_hour(state.vehicle_speed_m_s))} mph | "
                f"Boost={fmt_float(pascals_to_psi(state.boost_pressure_pa))} psi | "
                f"MAP={fmt_float(pascals_to_kilopascals(state.intake_manifold_pressure_pa))} kPa | "
                f"BARO={fmt_float(pascals_to_kilopascals(state.barometric_pressure_pa))} kPa | "
                f"Throttle={fmt_percent(state.throttle_position)}% | "
                f"Pedal={fmt_percent(state.accelerator_pedal_position)}% | "
                f"Load={fmt_percent(state.engine_load)}% | "
                f"MAF={fmt_float(kilograms_per_second_to_grams_per_second(state.mass_air_flow_kg_s), 2)} g/s | "
                f"Coolant={fmt_float(kelvin_to_fahrenheit(state.coolant_temperature_k))}°F | "
                f"IAT={fmt_float(kelvin_to_fahrenheit(state.intake_air_temperature_k))}°F | "
                f"Fuel={fmt_percent(state.fuel_level)}% | "
                f"Voltage={fmt_float(state.control_voltage_v, 2)}V"
            )

            time.sleep(args.rate)

    except KeyboardInterrupt:
        print()
        return 0

    finally:
        manager.disconnect()


if __name__ == "__main__":
    raise SystemExit(main())
