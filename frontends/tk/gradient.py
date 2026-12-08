# SPDX-License-Identifier: MIT

"""Theme-derived colors for the ORC control gradient."""


def gradient_shades(rgb: tuple[int, int, int]) -> tuple[str, ...]:
    """Return a subtle bottom highlight from a Tk 16-bit RGB color."""
    return tuple(
        "#"
        + "".join(
            f"{round(value / 257 + (255 - value / 257) * (0.09 * index / 15)):02x}" for value in rgb
        )
        for index in range(16)
    )
