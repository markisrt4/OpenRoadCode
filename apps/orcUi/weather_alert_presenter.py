# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""! @brief Convert decoded weather alerts into the UI event contract."""

from datetime import datetime

from messaging.contracts.weather import WeatherAlertData
from ui.weather import WeatherAlertUiEvent

WeatherAlertPresentationState = WeatherAlertUiEvent


class WeatherAlertPresenter:
    """! @brief Normalize decoded weather alerts into immutable UI events."""

    @staticmethod
    def present(data: WeatherAlertData) -> WeatherAlertUiEvent:
        """! @brief Convert the wire alert to a typed UI event with UTC timestamps.
        @param data Decoded input record from the corresponding wire message.
        @return Alert payload with UTC effective and expiration timestamps.
        """
        return WeatherAlertUiEvent(
            identifier=data.identifier,
            correlation_id=data.correlation_id,
            operation=data.operation,
            clear_reason=data.clear_reason,
            event=data.event,
            headline=data.headline,
            description=data.description,
            instruction=data.instruction,
            severity=data.severity,
            urgency=data.urgency,
            certainty=data.certainty,
            effective_at=datetime.fromisoformat(data.effective_at),
            onset_at=None if data.onset_at is None else datetime.fromisoformat(data.onset_at),
            expires_at=None if data.expires_at is None else datetime.fromisoformat(data.expires_at),
            sender=data.sender,
        )
