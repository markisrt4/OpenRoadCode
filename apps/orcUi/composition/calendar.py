# SPDX-License-Identifier: MIT
"""! @brief Compose the dashboard calendar and own its visible panel lifecycle."""

from dataclasses import dataclass, field
from datetime import date, datetime, tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from apps.orcUi.composition.appointment_navigation import create_appointment_estimate_cache
from apps.orcUi.theme_runtime import theme_bundle
from common.app_settings import AppSettingsStore
from controllers.calendar.appointment_monitor import AppointmentMonitor
from controllers.calendar.cached_calendar_provider import CachedCalendarProvider
from controllers.calendar.calendar_agenda import CalendarAgendaController
from controllers.calendar.calendar_coverage import covered_calendar_days
from controllers.calendar.calendar_event_cache import CalendarEventCache
from controllers.calendar.calendar_presentation import (
    CalendarAgendaPresentation,
    CalendarSelectionPresentation,
    calendar_health_view,
    event_view,
)
from controllers.calendar.calendar_query_if import CalendarQueryIf
from controllers.calendar.multi_account_cached_provider import MultiAccountCachedProvider
from controllers.calendar.multi_account_presentation import MultiAccountPresentation
from controllers.calendar.upcoming_appointments import upcoming_appointments
from controllers.connectivity.online_mode import saved_online_mode
from frontends.tk.calendar.calendar_screen import CalendarScreen
from frontends.tk.calendar.dashboard_screen import DashboardCalendarScreen
from frontends.tk.calendar.upcoming_panel import UpcomingPanel
from ui.calendar.calendar_models import AppointmentSnapshot
from ui.calendar.calendar_presentation_if import AppointmentMonitorIf
from ui.navigation.route_request_handler_if import RouteRequestHandlerIf


def _local_zone() -> tzinfo:
    try:
        return ZoneInfo("America/Detroit")
    except ZoneInfoNotFoundError:
        return datetime.now().astimezone().tzinfo or ZoneInfo("UTC")


@dataclass(frozen=True)
class CalendarConfiguration:
    """! @brief Shared configuration for all calendar consumers."""

    cache_path: Path = field(
        default_factory=lambda: Path.home() / ".local/share/openroadcode/calendar/events.sqlite3"
    )
    selection_path: Path = field(
        default_factory=lambda: Path.home() / ".config/openroadcode/calendar-selection.json"
    )
    accounts_path: Path = field(
        default_factory=lambda: Path.home() / ".config/openroadcode/calendar-accounts.json"
    )
    account_id: str = "caldav"
    zone: tzinfo = field(default_factory=_local_zone)

    def multi_account(self) -> MultiAccountPresentation:
        """! @brief Create presentation services for the configured account and cache paths.
        @param self Instance of CalendarConfiguration.
        @return Presentation service for the configured account list and on-disk caches.
        """
        return MultiAccountPresentation(
            self.accounts_path, self.accounts_path.parent / "calendar-accounts"
        )

    def health(self):
        """! @brief Read cached provider health using current online policy.
        @param self Instance of CalendarConfiguration.
        """
        if self.accounts_path.exists():
            return self.multi_account().health(offline=not saved_online_mode())
        return calendar_health_view(
            self.cache_path.with_suffix(".health.json"), offline=not saved_online_mode()
        )

    def selection(self):
        """! @brief Select the account-aware or legacy calendar selection provider.
        @param self Instance of CalendarConfiguration.
        """
        if self.accounts_path.exists():
            return self.multi_account()
        return CalendarSelectionPresentation(
            self.selection_path, self.cache_path.with_suffix(".catalog.json")
        )

    def coverage(self, day: date, days: int) -> frozenset[date]:
        """! @brief Read cached coverage for the configured account and timezone.
        @param self Instance of CalendarConfiguration.
        @param day Starting calendar date for the requested coverage.
        @param days Number of calendar days to inspect.
        @return Cached coverage for the configured account and timezone.
        """
        if self.accounts_path.exists():
            return self.multi_account().coverage(
                CalendarEventCache(self.cache_path), self.zone, day, days
            )
        return covered_calendar_days(
            CalendarEventCache(self.cache_path),
            self.account_id,
            self.selection_path,
            self.cache_path.with_suffix(".catalog.json"),
            self.zone,
            day,
            days,
        )

    def query(self) -> CalendarQueryIf:
        """! @brief Select the multi-account cache or legacy agenda provider.
        @param self Instance of CalendarConfiguration.
        @return An agenda controller using the account cache or legacy provider.
        """
        if self.accounts_path.exists():
            return CalendarAgendaController(
                MultiAccountCachedProvider(
                    self.accounts_path,
                    self.accounts_path.parent / "calendar-accounts",
                    CalendarEventCache(self.cache_path),
                ),
                self.zone,
            )
        provider = CachedCalendarProvider(
            self.account_id,
            CalendarEventCache(self.cache_path),
            selection_file=self.selection_path,
        )
        return CalendarAgendaController(provider, self.zone)


def configure_calendar(app, config: CalendarConfiguration | None = None):
    """! @brief Compose the calendar view and its controller with shared configuration.
    @param app Integrated ORC shell receiving the screen or runtime binding.
    @param config Configuration snapshot used by this composition.
    """
    config = config or CalendarConfiguration()

    settings = AppSettingsStore()

    def save_buffer(minutes: int) -> None:
        settings.update(appointment_arrival_minutes=minutes)

    def create_panel(parent):
        return CalendarScreen(
            parent,
            agenda=CalendarAgendaPresentation(
                config.query(),
                config.health,
                config.coverage,
            ),
            theme=theme_bundle(app.theme_mode),
            zone=config.zone,
            arrival_buffer=lambda: settings.load().appointment_arrival_minutes,
            save_arrival_buffer=save_buffer,
            selection=config.selection(),
        )

    screen = DashboardCalendarScreen(app, create_panel)
    app.register_screen("CALENDAR", screen, before="MEDIA")
    return screen


class HomeCalendarFactory:
    """! @brief Create calendar widgets that share one composition configuration."""

    def __init__(
        self,
        app,
        config: CalendarConfiguration | None = None,
        route_handler: RouteRequestHandlerIf | None = None,
    ):
        """! @brief Retain the shell, route handler, and optional shared calendar policy.
        @param self Instance of HomeCalendarFactory.
        @param app Integrated ORC shell receiving the screen or runtime binding.
        @param config Configuration snapshot used by this composition.
        @param route_handler Sink for semantic route requests.
        """
        self._route_handler = route_handler
        self._app = app
        config = config or CalendarConfiguration()
        self._zone = config.zone
        estimates = create_appointment_estimate_cache()

        def load():
            now = datetime.now(config.zone)
            query = config.query()
            events = upcoming_appointments(query, now, limit=1)
            return AppointmentSnapshot(
                tuple(event_view(event) for event in events),
                config.health(),
                len(config.coverage(now.date(), 7)) == 7,
                estimates.estimate(query, events[0]) if events else None,
            )

        self.monitor: AppointmentMonitorIf = AppointmentMonitor(load)

    def __call__(self, parent):
        """! @brief Build a calendar view for the supplied parent and attach its panel-owned
            controller.
        @param self Instance of HomeCalendarFactory.
        @param parent Tk widget that owns the new child.
        """
        return UpcomingPanel(
            parent,
            theme=theme_bundle(self._app.theme_mode),
            monitor=self.monitor,
            zone=self._zone,
            route_handler=self._route_handler,
        )


def create_home_calendar_factory(
    app,
    config: CalendarConfiguration | None = None,
    route_handler: RouteRequestHandlerIf | None = None,
):
    """! @brief Prepare the calendar factory used by Home and context views.
    @param app Integrated ORC shell receiving the screen or runtime binding.
    @param config Configuration snapshot used by this composition.
    @param route_handler Sink for semantic route requests.
    """
    return HomeCalendarFactory(app, config, route_handler)
