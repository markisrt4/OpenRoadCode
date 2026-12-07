"""Native aircraft map command contract."""

from collections.abc import Mapping
from math import radians

from controllers.adsb.aircraft_overlay import aircraft_geojson
from messaging.publisher_if import PublisherIf
from protocols.map_renderer.map_renderer_client import MapRendererClient
from protocols.map_renderer.map_renderer_protocol import MapRendererCommand
from ui.navigation import GeoPoint
from ui.navigation.aircraft_camera_if import AircraftCameraFrame, AircraftCameraMode


class RecordingPublisher(PublisherIf):
    def __init__(self) -> None:
        self.messages: list[tuple[str, Mapping[str, object]]] = []

    def publish(self, topic: str, payload: Mapping[str, object]) -> None:
        self.messages.append((topic, payload))


def test_aircraft_command_uses_dedicated_map_layer() -> None:
    publisher = RecordingPublisher()
    client = MapRendererClient(publisher=publisher)
    features = aircraft_geojson(
        [
            {
                "icao": "a1b2c3",
                "latitude": 42.3,
                "longitude": -83.1,
                "heading_deg": 90,
                "callsign": "TEST123",
            }
        ]
    )
    client.set_aircraft(features)
    topic, message = publisher.messages[-1]
    assert topic == "map.command"
    assert message["command"] == MapRendererCommand.SET_AIRCRAFT
    assert message["geojson"] == features


def test_empty_snapshot_publishes_clear() -> None:
    publisher = RecordingPublisher()
    MapRendererClient(publisher=publisher).set_aircraft(aircraft_geojson([]))
    geojson = publisher.messages[-1][1]["geojson"]
    assert isinstance(geojson, dict)
    assert geojson["features"] == []


def test_aircraft_camera_wire_angles_are_degrees_and_altitude_stays_si() -> None:
    publisher = RecordingPublisher()
    client = MapRendererClient(publisher=publisher)
    client.set_aircraft_camera(
        AircraftCameraFrame(
            AircraftCameraMode.ORBIT,
            GeoPoint(radians(42), radians(-83), 3000),
            radians(90),
            radians(-35),
        ),
        3,
        11,
    )
    topic, message = publisher.messages[-1]
    assert topic == "map.command"
    assert message["command"] == MapRendererCommand.SET_AIRCRAFT_CAMERA
    assert message["altitude_m"] == 3000
    assert message["bearing"] == 90
    assert message["pitch"] == 55
    assert message["sequence"] == 3
