# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Verify that the shell reports only observed, fresh diagnostics."""

from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock

from apps.orcUi.performance_status import PerformanceStatusPresenter, performance_status
from ui.system_diagnostics import (
    BatterySnapshot,
    OrcWorkloadSnapshot,
    SensorHealthSnapshot,
    ServiceSocketSnapshot,
    SystemDiagnosticsSnapshot,
)


def sample(**changes):
    """! @brief Build a performance sample with test-supplied field overrides.
    @param changes Overrides for the default performance sample fields.
    """
    return replace(
        SystemDiagnosticsSnapshot(
            sampled_at_unix_s=100,
            cpu_percent=20,
            memory_used_percent=40,
            disk_used_percent=50,
            workload=OrcWorkloadSnapshot(
                visibility="visible", cpu_percent=200, cpu_capacity_percent=25
            ),
        ),
        **changes,
    )


class PerformanceStatusTests(TestCase):
    """! @brief Exercise performance status with isolated dependencies."""

    def test_multicore_workload_and_unobserved_sensor_do_not_warn(self):
        """! @brief Verify that multicore workload and unobserved sensor do not warn.
        @param self Instance of PerformanceStatusTests.
        """
        status = performance_status(sample(sensors=(SensorHealthSnapshot("GPS", "gps"),)))
        self.assertEqual(status.text, "SYSTEM")
        self.assertEqual(status.tone, "accent_success")

    def test_pressure_boundaries_and_host_cpu(self):
        """! @brief Verify that pressure boundaries and host cpu.
        @param self Instance of PerformanceStatusTests.
        """
        for value, tone in (
            (79.9, "accent_success"),
            (80, "accent_warning"),
            (95, "accent_danger"),
        ):
            for key in ("cpu_percent", "memory_used_percent", "disk_used_percent"):
                with self.subTest(value=value, key=key):
                    self.assertEqual(performance_status(sample(**{key: value})).tone, tone)
        self.assertEqual(
            performance_status(
                sample(
                    workload=OrcWorkloadSnapshot(
                        visibility="visible", cpu_percent=640, cpu_capacity_percent=80
                    )
                )
            ).tone,
            "accent_warning",
        )

    def test_thermal_and_sensor_severity(self):
        """! @brief Verify that thermal and sensor severity.
        @param self Instance of PerformanceStatusTests.
        """
        for headroom, tone in ((10, "accent_warning"), (5, "accent_danger")):
            status = performance_status(sample(thermal_headroom_c=headroom))
            self.assertEqual(status.text, "SYSTEM")
            self.assertEqual(status.tone, tone)
        for state, tone in (
            ("stale", "accent_warning"),
            ("degraded", "accent_warning"),
            ("invalid", "accent_danger"),
        ):
            self.assertEqual(
                performance_status(
                    sample(sensors=(SensorHealthSnapshot("GPS", "gps", state=state),))
                ).tone,
                tone,
            )
        self.assertEqual(
            performance_status(sample(cpu_percent=80, thermal_headroom_c=5)).tone, "accent_danger"
        )

    def test_services_warn_only_for_observed_failures(self):
        """! @brief Verify that services warn only for observed failures.
        @param self Instance of PerformanceStatusTests.
        """
        for state in ("dropping", "stopped"):
            self.assertEqual(
                performance_status(
                    sample(services=(ServiceSocketSnapshot("Broker", state=state),))
                ).tone,
                "accent_danger",
            )
        self.assertEqual(
            performance_status(sample(services=(ServiceSocketSnapshot("Optional"),))).text, "SYSTEM"
        )

    def test_battery_health_is_separate_from_cpu_thermal_thresholds(self):
        """! @brief Verify that battery health is separate from cpu thermal thresholds.
        @param self Instance of PerformanceStatusTests.
        """
        self.assertEqual(
            performance_status(
                sample(
                    battery=BatterySnapshot(state="available", temperature_c=30.1, health="GOOD")
                )
            ).tone,
            "accent_success",
        )
        self.assertEqual(
            performance_status(
                sample(battery=BatterySnapshot(state="available", health="OVERHEAT"))
            ).tone,
            "accent_danger",
        )
        self.assertEqual(
            performance_status(
                sample(battery=BatterySnapshot(state="available", health="COLD"))
            ).tone,
            "accent_warning",
        )

    def test_missing_partial_and_stale_readings_are_neutral(self):
        """! @brief Verify that missing partial and stale readings are neutral.
        @param self Instance of PerformanceStatusTests.
        """
        for value in (
            SystemDiagnosticsSnapshot(),
            sample(memory_used_percent=None),
            sample(workload=OrcWorkloadSnapshot(visibility="partial", cpu_capacity_percent=20)),
        ):
            self.assertEqual(performance_status(value).tone, "text_muted")
        self.assertEqual(performance_status(sample(cpu_percent=99), stale=True).text, "SYSTEM")
        self.assertEqual(performance_status(sample()).text, "SYSTEM")

    def test_real_pressure_is_visible_despite_missing_other_data(self):
        """! @brief Verify that real pressure is visible despite missing other data.
        @param self Instance of PerformanceStatusTests.
        """
        self.assertEqual(
            performance_status(sample(workload=OrcWorkloadSnapshot(), disk_used_percent=96)).tone,
            "accent_danger",
        )


class PresenterTests(TestCase):
    """! @brief Exercise presenter with isolated dependencies."""

    def setUp(self):
        """! @brief Initialize fresh test dependencies before each case.
        @param self Instance of PresenterTests.
        """
        self.now = 0
        self.callbacks = []
        self.host = Mock()
        self.host.schedule_ui_callback.side_effect = self.schedule
        self.provider = Mock()
        self.provider.snapshot.return_value = sample()
        self.present = Mock()
        self.presenter = PerformanceStatusPresenter(
            self.host, self.provider, self.present, clock=lambda: self.now
        )

    def schedule(self, delay, callback):
        """! @brief Record scheduled work for controlled execution by the test.
        @param self Instance of PresenterTests.
        @param delay Delay argument recorded by the fake scheduler.
        @param callback Pending callback recorded for explicit delivery by the test.
        """
        self.assertEqual(delay, 1000)
        self.callbacks.append(callback)
        return len(self.callbacks)

    def test_start_is_idempotent_and_close_cancels_loop(self):
        """! @brief Verify that start is idempotent and close cancels loop.
        @param self Instance of PresenterTests.
        """
        self.presenter.start()
        self.presenter.start()
        self.assertEqual(len(self.callbacks), 1)
        self.presenter.close()
        self.host.cancel_ui_callback.assert_called_once_with(1)
        self.callbacks[-1]()
        self.assertEqual(self.present.call_count, 1)

    def test_frozen_cache_goes_neutral_and_recovers_on_new_sample(self):
        """! @brief Verify that frozen cache goes neutral and recovers on new sample.
        @param self Instance of PresenterTests.
        """
        self.presenter.start()
        self.now = 4
        self.callbacks[-1]()
        self.assertEqual(self.present.call_args.args[0].tone, "text_muted")
        self.provider.snapshot.return_value = sample(sampled_at_unix_s=101)
        self.callbacks[-1]()
        self.assertEqual(self.present.call_args.args[0].tone, "accent_success")

    def test_provider_failure_is_neutral_and_loop_continues(self):
        """! @brief Verify that provider failure is neutral and loop continues.
        @param self Instance of PresenterTests.
        """
        self.provider.snapshot.side_effect = RuntimeError("unavailable")
        self.presenter.start()
        self.assertEqual(self.present.call_args.args[0].tone, "text_muted")
        self.assertEqual(len(self.callbacks), 1)
