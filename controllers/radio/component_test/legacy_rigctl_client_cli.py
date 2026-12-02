# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

from controllers.radio import RadioController, RadioMode, RadioPreset
from controllers.radio.adapters.rigctl_radio_backend import RigctlRadioBackend
from protocols.rigctl.rigctl_client import RigctlClient

AM = RadioMode("AM", 8000, 1000)
NFM = RadioMode("FM", 12000, 5000)
WFM = RadioMode("WFM", 180000, 100000)

stations = [
    RadioPreset("NOAA WX 162.550", 162_550_000, NFM),
    RadioPreset("Airband Guard", 121_500_000, AM),
    RadioPreset("FM 101.1", 101_100_000, WFM),
]

client = RigctlClient(host="127.0.0.1", port=4532)
backend = RigctlRadioBackend(client)

radio = RadioController(backend, stations, NFM)

radio.start()
radio.tune_preset_index(0)
radio.frequency_up()
