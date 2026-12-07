"""Touch controls and instruments for the embedded virtual aircraft."""

import math
import tkinter as tk

from ui.navigation.virtual_flight_if import FlightAction, VirtualFlightControlIf
from ui.ui_widget import UiWidget

_CONTROLS = (
    ("Start", FlightAction.START),
    ("Stop", FlightAction.STOP),
    ("Pause / Resume", FlightAction.PAUSE),
    ("Reset", FlightAction.RESET),
    ("Camera", FlightAction.CAMERA),
    ("Turn L", FlightAction.LEFT),
    ("Turn R", FlightAction.RIGHT),
    ("Climb", FlightAction.CLIMB),
    ("Descend", FlightAction.DESCEND),
    ("Level", FlightAction.STRAIGHT),
    ("Speed +", FlightAction.FASTER),
    ("Speed −", FlightAction.SLOWER),
)


class VirtualFlightBar(tk.Frame, UiWidget):
    """Send semantic commands and render the latest flight snapshot."""

    def __init__(self, parent: tk.Misc, handler: VirtualFlightControlIf) -> None:
        super().__init__(parent)
        self._handler = handler
        self._instruments = tk.StringVar(master=self)
        tk.Label(self, textvariable=self._instruments).pack(fill=tk.X)
        controls = tk.Frame(self)
        controls.pack(fill=tk.X)
        self._buttons: dict[FlightAction, tk.Button] = {}
        for label, action in _CONTROLS:
            button = tk.Button(controls, text=label, pady=7, command=lambda a=action: self._send(a))
            button.pack(side=tk.LEFT, fill=tk.X, expand=True)
            self._buttons[action] = button

    def _send(self, action: FlightAction) -> None:
        self._handler.request_flight(action)
        self.refresh()

    def refresh(self) -> None:
        frame = self._handler.flight_frame
        if frame is None:
            value = "Virtual flight · arrows steer · Space pauses · C changes camera"
        else:
            value = (
                f"{frame.view.value.title()}{' · Paused' if frame.paused else ''}"
                f"   Altitude {frame.position.altitude_m or 0:.0f} m"
                f"   Speed {frame.speed_m_s:.0f} m/s   Climb {frame.climb_m_s:+.0f} m/s"
                f"   Heading {math.degrees(frame.course_rad):03.0f}°"
            )
        self._instruments.set(value)
        for action, button in self._buttons.items():
            enabled = (frame is None) == (action is FlightAction.START)
            button.configure(state=tk.NORMAL if enabled else tk.DISABLED)
