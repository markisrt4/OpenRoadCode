# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Keep application-specific injection policy at the ORC boundary."""

from forge_platform.android.bridge import AndroidLocationSample
from forge_platform.android.bridge import AndroidSensorBridgeClient as BridgeClient
from forge_platform.android.sensors import AndroidImuSample

__all__ = ["AndroidImuSample", "AndroidLocationSample", "AndroidSensorBridgeClient"]


class AndroidSensorBridgeClient(BridgeClient):
    """! @brief Extend shared companion access with radar scenarios."""

    def read_environmental_injection(self) -> str:
        """Read the active environmental radar injection scenario."""
        payload = self._get_json("/injector/environmental")
        scenario = payload.get("radar_scenario")
        if not isinstance(scenario, str):
            raise RuntimeError(
                "Android sensor bridge returned invalid environmental injection state"
            )
        return scenario.upper()
