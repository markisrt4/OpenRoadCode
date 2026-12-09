"""! @brief Compact, labelled icon actions inside the selected POI card."""

from pathlib import Path

_ASSETS = Path(__file__).with_name("assets")


def load_poi_action_icon(parent, filename, toolkit):
    """! @brief Load one bundled presentation asset; business icons arrive via contracts.
    @param parent Tk widget that owns the new child.
    @param filename Asset file name to resolve for the control.
    @param toolkit Tk-compatible widget and image toolkit used by the helper.
    """
    return toolkit.PhotoImage(master=parent, file=str(_ASSETS / filename))


def build_poi_icon_button(panel, parent, filename, label, command, toolkit):
    """! @brief Create a themed POI action button with icon and text fallback.
    @param panel ORC panel whose presentation is being composed or updated.
    @param parent Tk widget that owns the new child.
    @param filename Asset file name to resolve for the control.
    @param label Human-readable label used in the UI.
    @param command Callback invoked when the control is activated.
    @param toolkit Tk-compatible widget and image toolkit used by the helper.
    """
    ui = panel._theme_bundle.ui
    icon = load_poi_action_icon(parent, filename, toolkit)
    button = toolkit.Button(
        parent,
        image=icon,
        text=label,
        compound=toolkit.TOP,
        command=command,
        bg=ui.surface_alt,
        activebackground=ui.control_active,
        fg=ui.accent_primary,
        disabledforeground=ui.text_muted,
        relief=toolkit.FLAT,
        borderwidth=0,
        highlightthickness=0,
        font=("Sans", 10, "bold"),
        padx=0,
        pady=2,
        width=88,
        height=72,
        takefocus=True,
    )
    button._action_icon = icon

    def release_icon(event):
        if event.widget is button:
            button._action_icon = None

    button.bind("<Destroy>", release_icon, add="+")
    button.pack(side=toolkit.LEFT, padx=4)
    return button


def build_earth_control(panel, parent, poi, action, toolkit) -> None:
    """! @brief Install the Earth-exploration control in the POI card.
    @param panel ORC panel whose presentation is being composed or updated.
    @param parent Tk widget that owns the new child.
    @param poi Selected place and the metadata used to build its actions.
    @param action Semantic action to request from the bound feature handler.
    @param toolkit Tk-compatible widget and image toolkit used by the helper.
    """
    panel._earth_button = build_poi_icon_button(
        panel, parent, "earth.png", "Earth", lambda: panel._execute_poi_action(poi, action), toolkit
    )
    panel._earth_icon = panel._earth_button._action_icon
    panel._earth_offline_icon = toolkit.PhotoImage(
        master=parent, file=str(_ASSETS / "earth_offline.png")
    )
    button = panel._earth_button

    def release_earth_icons(event):
        if event.widget is button and panel._earth_button is button:
            panel._earth_icon = None
            panel._earth_offline_icon = None
            panel._earth_button = None

    button.bind("<Destroy>", release_earth_icons, add="+")
    panel._add_tooltip(panel._earth_button, "Explore this place in Google Earth (separate window)")
    panel._refresh_poi_action_buttons()
