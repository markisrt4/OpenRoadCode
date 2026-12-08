# SPDX-License-Identifier: MIT

"""Small schematic illustrations for the navigation view picker."""

import tkinter as tk

from ui.navigation.navigation_experience_if import NavigationExperience


def draw_view_preview(
    parent: tk.Misc, experience: NavigationExperience, *, compact: bool
) -> tk.PhotoImage:
    """Draw schematic previews without relying on map data or device fonts."""
    width, height = (64, 40) if compact else (76, 50)
    image = tk.PhotoImage(master=parent, width=width, height=height)

    def rect(color, x, y, right, bottom):
        left, top = x * width // 76, y * height // 50
        image.put(
            color,
            to=(left, top, max(left + 1, right * width // 76), max(top + 1, bottom * height // 50)),
        )

    if experience is NavigationExperience.TERRAIN:
        rect("#17394e", 0, 0, 76, 50)
        for y in range(9, 50):
            spread = y - 9
            rect("#294e58", max(0, 53 - spread), min(y + 3, 49), 76, min(y + 4, 50))
            rect(
                "#688878" if y < 22 else "#426e62",
                max(0, 28 - spread),
                y,
                min(76, 29 + spread),
                y + 1,
            )
            if y > 22 and y % 7 == 0:
                rect("#8aa99a", max(0, 32 - spread), y, min(76, 25 + spread), y + 1)
        return image

    road = experience is NavigationExperience.ROAD
    rect("#122936" if road else "#253247", 0, 0, 76, 50)
    rect("#23463d" if road else "#3b4854", 4, 4, 20, 14)
    street = "#3d5c69" if road else "#556477"
    for x in (10, 26, 47, 65):
        rect(street, x, 0, x + 2, 50)
    for y in (11, 24, 38):
        rect(street, 0, y, 76, y + 2)
    if road:
        rect("#00c4f3", 7, 36, 29, 40)
        rect("#00c4f3", 25, 23, 29, 40)
        rect("#00c4f3", 25, 23, 64, 27)
        rect("#edfaff", 61, 21, 67, 29)
    else:
        for x in range(7, 67):
            y = 39 - x // 2
            color = "#b393ff" if x < 28 or x > 46 else "#ffac61"
            rect(color, x, y, x + 2, y + 4)
        rect("#f3eaff", 63, 4, 70, 12)
    return image
