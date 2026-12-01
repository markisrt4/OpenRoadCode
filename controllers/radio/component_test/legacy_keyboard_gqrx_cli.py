# SPDX-License-Identifier: MIT
"""Exercise the legacy keyboard controls with the Gqrx command preview."""

import curses
import sys

from controllers.radio.component_test.legacy_keyboard_radio_cli import run_keyboard
from protocols.gqrx.GqrxCtrl import GqrxCtrl

if __name__ == "__main__":
    curses.wrapper(run_keyboard, GqrxCtrl(sys.argv[1], True))
