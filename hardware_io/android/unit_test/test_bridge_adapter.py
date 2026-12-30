"""! @brief Preserve companion injection behavior."""

from unittest.mock import patch

from hardware_io.android.sensor_bridge_client import AndroidSensorBridgeClient


def test_environmental_scenario() -> None:
    client = AndroidSensorBridgeClient()
    with patch.object(client, "_get_json", return_value={"radar_scenario": "rain"}) as get:
        assert client.read_environmental_injection() == "RAIN"
        get.assert_called_once_with("/injector/environmental")
