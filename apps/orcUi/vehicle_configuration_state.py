# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Shared vehicle-configuration state for the integrated ORC UI."""

from __future__ import annotations

from collections.abc import Callable

from controllers.automotive import VehicleConfiguration


class VehicleConfigurationState:
    """! @brief Own the current vehicle configuration and publish changes."""

    def __init__(
        self,
        configuration: VehicleConfiguration,
        *,
        save: Callable[[VehicleConfiguration], None] | None = None,
    ) -> None:
        """! @brief Retain the initial vehicle configuration and optional persistence callback.
        @param self Instance of VehicleConfigurationState.
        @param configuration Current configuration snapshot.
        @param save Optional callback persisting vehicle configuration updates.
        """
        self._configuration = configuration
        self._save = save
        self._observers: list[Callable[[VehicleConfiguration], None]] = []

    @property
    def configuration(self) -> VehicleConfiguration:
        """! @brief Expose the retained vehicle configuration.
        @param self Instance of VehicleConfigurationState.
        @return The retained vehicle configuration.
        """
        return self._configuration

    def observe(
        self,
        observer: Callable[[VehicleConfiguration], None],
    ) -> None:
        """! @brief Register an observer and publish the currently retained configuration.
        @param self Instance of VehicleConfigurationState.
        @param observer Callback receiving the published state.
        """
        self._observers.append(observer)

    def update(self, configuration: VehicleConfiguration) -> None:
        """! @brief Save and publish a new configuration when it changes.
        @param self Instance of VehicleConfigurationState.
        @param configuration Current configuration snapshot.
        """
        if configuration == self._configuration:
            return
        self._configuration = configuration
        if self._save is not None:
            self._save(configuration)
        for observer in tuple(self._observers):
            observer(configuration)
