# SPDX-License-Identifier: MIT
"""Display the bands in the original radio configuration."""

import json
from pathlib import Path
from typing import TypedDict


class LegacyBand(TypedDict):
    name: str
    demod: str
    freq_start: int
    freq_end: int
    freq_jump: int


def load_legacy_bands() -> tuple[LegacyBand, ...]:
    path = Path(__file__).resolve().parents[3] / "config" / "RadioConfig.json"
    with path.open(encoding="utf-8") as config:
        payload = json.load(config)
    bands: list[LegacyBand] = []
    for record in payload["radio_config"]["stations"]:
        bands.append(
            LegacyBand(
                name=str(record["name"]),
                demod=str(record["demod"]),
                freq_start=int(record["freq_start"]),
                freq_end=int(record["freq_end"]),
                freq_jump=int(record["freq_jump"]),
            )
        )
    return tuple(bands)


def main() -> None:
    for band in load_legacy_bands():
        print("Name = " + band["name"])
        print("Demod = " + band["demod"])
        print("Start = " + str(band["freq_start"]))
        print("End = " + str(band["freq_end"]))
        print("Jump = " + str(band["freq_jump"]) + "\n\n")


if __name__ == "__main__":
    main()
