# SPDX-License-Identifier: MIT
"""Exercise the legacy radio bands with curses keyboard controls."""

import curses

from controllers.radio import RadioController, RadioMode, RadioRange
from controllers.radio.component_test.legacy_radio_config_cli import LegacyBand, load_legacy_bands
from controllers.radio.component_test.radio_controller_cli import RecordingBackend
from protocols.gqrx.GqrxCtrl import GqrxCtrl


def build_radio(band: LegacyBand) -> RadioController:
    return RadioController(
        RecordingBackend(),
        [],
        RadioMode(band["demod"], 0, max(1, band["freq_jump"])),
        RadioRange(band["freq_start"], band["freq_end"], band["freq_start"]),
    )


def run_keyboard(screen: curses.window, gqrx: GqrxCtrl | None = None) -> None:
    bands = load_legacy_bands()
    index = 0
    radio = build_radio(bands[index])
    frequency = radio.current_frequency_hz
    while True:
        screen.erase()
        screen.addstr(0, 0, "Use Left/Right to tune, Up to change bands, or Q to quit.")
        screen.addstr(1, 0, f"Freq={frequency}")
        screen.addstr(2, 0, f"Band Name={bands[index]['name']}")
        char = screen.getch()
        if char == ord("q"):
            return
        if char == curses.KEY_RIGHT:
            frequency = radio.frequency_up()
        elif char == curses.KEY_LEFT:
            frequency = radio.frequency_down()
        elif char == curses.KEY_UP:
            index = (index + 1) % len(bands)
            band = bands[index]
            radio = build_radio(band)
            frequency = radio.current_frequency_hz
            if gqrx is not None:
                gqrx.gqrxSetDemodMode(band["demod"])
        else:
            continue
        if gqrx is not None:
            gqrx.gqrxTuneFreq(frequency)


if __name__ == "__main__":
    curses.wrapper(run_keyboard)
