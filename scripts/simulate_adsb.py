# SPDX-License-Identifier: MIT
"""Publish synthetic aircraft snapshots to a local ORC development instance."""

import argparse
import json
import math
import time
import uuid

import zmq


def snapshot(
    publisher: str, sequence: int, elapsed: float, latitude: float, longitude: float
) -> dict[str, object]:
    """Generate three moving synthetic aircraft around the requested center."""
    aircraft = []
    for index in range(3):
        angle = elapsed / (25 + index * 10) + index * math.tau / 3
        radius = 0.025 + index * 0.012
        aircraft.append(
            {
                "icao": f"F0{index:04X}",
                "callsign": f"SIM{index + 1:03d}",
                "latitude": latitude + radius * math.sin(angle),
                "longitude": longitude + radius * math.cos(angle),
                "altitude_ft": 3500 + index * 2500,
                "speed_kt": 150 + index * 50,
                "heading_deg": math.degrees(
                    math.atan2(-math.sin(angle) * math.cos(math.radians(latitude)), math.cos(angle))
                )
                % 360,
                "vertical_rate_fpm": 0,
                "last_seen": time.time(),
            }
        )
    return {
        "schema_version": 1,
        "publisher_id": publisher,
        "sequence": sequence,
        "running": True,
        "aircraft": aircraft,
    }


def main() -> None:
    """Run a loopback-only synthetic ADS-B publisher until interrupted."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lat", type=float, default=42.3314)
    parser.add_argument("--lon", type=float, default=-83.0458)
    args = parser.parse_args()
    if not (-89.9 < args.lat < 89.9 and -179.9 < args.lon < 179.9):
        parser.error("Center must be within supported latitude and longitude bounds")
    publisher = f"simulation-{uuid.uuid4()}"
    context = zmq.Context()
    socket = context.socket(zmq.PUB)
    socket.setsockopt(zmq.LINGER, 0)
    try:
        socket.bind("tcp://127.0.0.1:5575")
        print("Synthetic ADS-B: tcp://127.0.0.1:5575 (Ctrl+C to stop)", flush=True)
        start = time.monotonic()
        sequence = 0
        while True:
            sequence += 1
            payload = snapshot(publisher, sequence, time.monotonic() - start, args.lat, args.lon)
            socket.send(
                b"adsb.snapshot "
                + json.dumps({"schema_version": 1, "payload": payload}).encode()
            )
            time.sleep(0.25)
    except KeyboardInterrupt:
        pass
    finally:
        socket.close()
        context.term()


if __name__ == "__main__":
    main()
