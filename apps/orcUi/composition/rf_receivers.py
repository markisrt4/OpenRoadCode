# SPDX-License-Identifier: MIT
"""! @brief Compose managed SDRForge receiver lifecycles and service endpoints."""

from __future__ import annotations

import os
import subprocess

from common.resource_cleanup import close_resources
from common.xdg_paths import openroadcode_config_dir
from controllers.radio.managed_receivers import ManagedReceivers
from controllers.radio.receiver_acquisition import ReceiverAcquisitionController
from controllers.radio.receiver_assignments import ReceiverAssignmentStore
from controllers.radio.receiver_ownership import ReceiverOwnershipController
from hardware_io.rf.receiver_discovery_if import ReceiverDevice, ReceiverDiscoveryIf
from hardware_io.rf.sdrforge_acquisition_adapter import SdrforgeAcquisitionAdapter
from hardware_io.rf.sdrforge_adsb_acquisition import SdrForgeAdsbAcquisition
from services.linux.sdrforge_instance import SdrForgeSystemdInstance

RADIO_REST = "http://127.0.0.1:5570"
WEATHER_REST = "http://127.0.0.1:5572"
ADSB_REST = "http://127.0.0.1:5574"


class ManagedReceiverServices:
    """! @brief Share the primary instance for one receiver and use a secondary one for NOAA."""

    def __init__(
        self,
        token: str,
        ownership: ReceiverOwnershipController,
        assignments: ReceiverAssignmentStore,
        discovery: ReceiverDiscoveryIf,
    ) -> None:
        """! @brief Bind receiver discovery, assignment, ownership, and acquisition resources.
        @param self Instance of ManagedReceiverServices.
        @param token Host service credential used to configure managed receiver acquisition.
        @param ownership Coordinator enforcing exclusive ownership of incompatible RF consumers.
        @param assignments Persistent receiver-to-feature assignment store.
        @param discovery Backend that discovers receiver device identities.
        """
        self._ownership = ownership
        self._assignments = assignments
        self.acquisition = ReceiverAcquisitionController(ownership)
        self._consumers = ManagedReceivers(self.acquisition, assignments, discovery)
        self._radio = self._adapter(token, "libsdrforge.service", RADIO_REST)
        self._weather = self._adapter(token, "libsdrforge-weather.service", WEATHER_REST)
        self._token = token
        self._adsb_adapter: SdrForgeAdsbAcquisition | None = None
        self._adsb_device: ReceiverDevice | None = None
        self._adsb_unit: str | None = None
        self._suspended_consumer: str | None = None

    @staticmethod
    def _adapter(token: str, unit: str, endpoint: str) -> SdrforgeAcquisitionAdapter:
        instance = SdrForgeSystemdInstance(unit, endpoint)
        return SdrforgeAcquisitionAdapter(token, endpoint, ensure_ready=instance.ensure_ready)

    def guard_radio_control(self) -> None:
        """! @brief Reject radio control while NOAA owns the shared receiver.
        @param self Instance of ManagedReceiverServices.
        @exception RuntimeError NOAA currently owns the shared radio receiver.
        """
        if self.acquisition.uses_adapter("weather", self._radio):
            raise RuntimeError(
                "NOAA owns the shared receiver. Choose Start Receiver to switch to radio."
            )

    def start_radio(self) -> None:
        """! @brief Request radio ownership using the configured receiver assignment.
        @param self Instance of ManagedReceiverServices.
        """
        device = self._consumers.assignment("radio")
        for lease in self._ownership.snapshot():
            if lease.identity == device.identity and lease.consumer == "weather":
                self._consumers.stop("weather")
        self._start_sdrforge("radio", device, self._radio)

    def stop_radio(self) -> None:
        """! @brief Release the managed radio receiver.
        @param self Instance of ManagedReceiverServices.
        """
        self._consumers.stop("radio")

    def start_weather(self) -> str:
        """! @brief Acquire the configured weather receiver and report its service endpoint.
        @param self Instance of ManagedReceiverServices.
        @return REST endpoint of the shared or dedicated weather receiver instance.
        """
        device = self._consumers.assignment("weather")
        shared = self._assignments.load().radio == device.identity
        adapter = self._radio if shared else self._weather
        self._start_sdrforge("weather", device, adapter)
        return RADIO_REST if shared else WEATHER_REST

    def _start_sdrforge(
        self, consumer: str, device: ReceiverDevice, adapter: SdrforgeAcquisitionAdapter
    ) -> None:
        for lease in self._ownership.snapshot():
            if lease.consumer == consumer:
                if lease.identity == device.identity and adapter.active(device):
                    return
                self._consumers.stop(consumer)
        self._consumers.start(consumer, device, adapter)

    def adsb_active(self) -> bool:
        """! @brief Report whether the managed ADS-B acquisition is active.
        @param self Instance of ManagedReceiverServices.
        @return Whether the managed ADS-B acquisition is active.
        """
        return (
            self._adsb_adapter is not None
            and self._adsb_device is not None
            and self._adsb_adapter.active(self._adsb_device)
        )

    def set_adsb_tracking(self, enabled: bool, *, restore: bool = True) -> bool:
        """! @brief Switch managed ADS-B acquisition using receiver ownership and service policy.
        @param self Instance of ManagedReceiverServices.
        @param enabled True to acquire the configured ADS-B receiver or False to release it.
        @exception RuntimeError The managed ADS-B unit could not be stopped.
        @param restore Whether previously displaced RF consumers should be restored.
        @return Whether managed ADS-B is active after the operation.
        """
        if not enabled:
            self._consumers.stop("adsb")
            if self._adsb_unit is not None:
                result = subprocess.run(
                    ["systemctl", "--user", "stop", self._adsb_unit],
                    capture_output=True,
                    text=True,
                    timeout=12,
                    check=False,
                )
                if result.returncode:
                    raise RuntimeError(f"Cannot retire ADS-B service: {result.stderr.strip()}")
                self._adsb_unit = None
            self._adsb_adapter = None
            self._adsb_device = None
            if restore and self._suspended_consumer is not None:
                consumer = self._suspended_consumer
                if consumer == "radio":
                    self.start_radio()
                else:
                    self.start_weather()
                self._suspended_consumer = None
            return False
        device = self._consumers.assignment("adsb")
        if self._adsb_device == device and self.adsb_active():
            return True
        self.set_adsb_tracking(False)
        for lease in self._ownership.snapshot():
            if lease.identity == device.identity and lease.consumer in ("radio", "weather"):
                self._consumers.stop(lease.consumer)
                self._suspended_consumer = lease.consumer
        unit = subprocess.run(
            ["systemd-escape", "--template=libsdrforge-adsb@.service", "--", device.serial],
            capture_output=True,
            text=True,
            check=True,
            timeout=5,
        ).stdout.strip()
        self._adsb_unit = unit
        instance = SdrForgeSystemdInstance(unit, ADSB_REST)
        adapter = SdrForgeAdsbAcquisition(
            self._token, ADSB_REST, device.serial, instance.ensure_ready
        )
        self._adsb_adapter = adapter
        self._adsb_device = device
        try:
            self._consumers.start("adsb", device, adapter)
        except Exception as error:
            try:
                self.set_adsb_tracking(False)
            except Exception as cleanup_error:
                error.add_note(f"ADS-B rollback failed: {cleanup_error}")
            raise
        return True

    def close(self) -> None:
        """! @brief Release radio, NOAA, and ADS-B acquisitions during shutdown.
        @param self Instance of ManagedReceiverServices.
        """
        close_resources(
            self.stop_radio,
            lambda: self._consumers.stop("weather"),
            lambda: self.set_adsb_tracking(False, restore=False),
        )
        marker = openroadcode_config_dir("rf-acquisition.env.in-use")
        try:
            if marker.read_text().strip() == str(os.getpid()):
                marker.unlink()
        except FileNotFoundError:
            pass
