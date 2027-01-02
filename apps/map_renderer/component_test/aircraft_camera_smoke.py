# SPDX-License-Identifier: MIT
"""Verify aircraft camera application and restoration with a built native renderer."""

import argparse
import json
import os
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import zmq

BASE_MAP = {
    "version": 8,
    "sources": {},
    "layers": [
        {"id": "background", "type": "background", "paint": {"background-color": "#152331"}}
    ],
}


def run(renderer: Path) -> None:
    """Launch an offline style against private camera command and event endpoints."""
    with TemporaryDirectory(prefix="orc-cam-") as temp, zmq.Context() as context:
        root = Path(temp)
        config = root / "navigation.toml"
        config.write_text(
            f'[map_renderer]\ndata_root="{root}"\ncache_root="{root}"\n'
            'style="style.json"\ncache="cache.db"\n',
            encoding="utf-8",
        )
        (root / "style.json").write_text(json.dumps(BASE_MAP), encoding="utf-8")
        commands = f"ipc://{root / 'commands'}"
        events = f"ipc://{root / 'events'}"
        with context.socket(zmq.PUB) as command, context.socket(zmq.SUB) as event:
            command.bind(commands)
            event.setsockopt(zmq.SUBSCRIBE, b"map.camera.")
            event.bind(events)
            with subprocess.Popen(
                [str(renderer.resolve())],
                env={
                    **os.environ,
                    "OPENROADCODE_NAVIGATION_CONFIG": str(config),
                    "OPENROADCODE_BROKER_PUBLISHER_ENDPOINT": events,
                    "OPENROADCODE_BROKER_SUBSCRIBER_ENDPOINT": commands,
                },
            ) as process:
                try:
                    verify(command, event)
                finally:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()


def verify(command: zmq.Socket[bytes], event: zmq.Socket[bytes]) -> None:
    """Require native readback for overhead, an altitude-aware view, and restoration."""
    previous = {
        "command": "set_camera",
        "latitude": 42.22,
        "longitude": -83.16,
        "bearing": 21,
        "pitch": 12,
        "zoom": 10,
    }
    pose = {"command": "set_aircraft_camera", "latitude": 42.25, "longitude": -83.12, "zoom": 11}

    def publish(payload: dict[str, object]) -> None:
        command.send_multipart([b"map.command", json.dumps(payload).encode()])

    def wait(topic: bytes, matches, payload=None) -> None:
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            if payload is not None:
                publish(payload)
            if event.poll(100):
                name, data = event.recv_multipart()
                if name == topic and matches(json.loads(data)):
                    return
        raise RuntimeError(f"Renderer did not confirm {topic.decode()} for {payload}")

    wait(b"map.camera.aircraft", lambda report: report["version"] == 1)
    wait(b"map.camera.changed", lambda report: abs(report["latitude"] - 42.22) < 0.0003, previous)
    for sequence, altitude, heading, pitch in ((1, None, 0, 0), (2, 3200, 65, 55)):
        wait(
            b"map.camera.aircraft",
            lambda report, expected=sequence: report["applied"] == expected,
            {
                **pose,
                "sequence": sequence,
                "altitude_m": altitude,
                "bearing": heading,
                "pitch": pitch,
            },
        )
    wait(
        b"map.camera.changed",
        lambda report: all(
            abs(report[key] - previous[key]) < 0.0003
            for key in (
                "latitude",
                "longitude",
                "zoom",
                "pitch",
                "bearing",
            )
        ),
        previous,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("renderer", type=Path)
    run(parser.parse_args().renderer)
    print("Native aircraft camera applied overhead and altitude-aware poses and restored map state")


if __name__ == "__main__":
    main()
