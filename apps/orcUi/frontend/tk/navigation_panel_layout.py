# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Tk widget construction helpers for the ORC navigation panel."""

import logging
import os
import tkinter as tk
from dataclasses import replace

from common.logging.structured import event
from ui.navigation.map_layer_controls import MapLayerAction, MapLayerControls

from .map_disabled_placeholder import MapDisabledPlaceholder
from .navigation_poi_card_layout import build_poi_card


def build_navigation_panel(panel) -> None:
    """! @brief Build the navigation panel widget hierarchy.
    @param panel ORC panel whose presentation is being composed or updated.
    """
    ui = panel._theme_bundle.ui
    panel.grid_rowconfigure(1, weight=1)
    panel.grid_rowconfigure(2, weight=0)
    panel.grid_columnconfigure(0, weight=1)
    bar = tk.Frame(panel, bg=ui.surface_alt, height=48, highlightthickness=0)
    bar.grid(row=0, column=0, sticky="ew", pady=(0, 4))
    bar.grid_propagate(False)
    # Drawer widgets are built after the native host so they occupy a separate
    # grid column, never covering an X11 child window.
    panel._navigation_toolbar = bar

    guidance = tk.Frame(panel, bg=ui.surface, highlightthickness=1, highlightbackground=ui.border)
    guidance.grid(row=2, column=0, sticky="ew", pady=(4, 0))
    tk.Label(
        guidance, text="ROUTE", bg=ui.surface, fg=ui.text_muted, font=("Sans", 8, "bold")
    ).pack(side=tk.LEFT, padx=6)
    tk.Label(
        guidance,
        textvariable=panel._guidance_instruction,
        bg=ui.surface,
        fg=ui.text,
        font=("Sans", 10, "bold"),
        anchor="w",
    ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(8, 6), pady=4)
    panel._simulate_button = tk.Button(
        guidance,
        text="Simulate",
        command=panel._toggle_route_simulation,
        bg=ui.control_background,
        fg=ui.accent_warning,
        activebackground=ui.control_active,
        activeforeground="#ffffff",
        relief=tk.FLAT,
        highlightthickness=1,
        highlightbackground=ui.border,
        font=("Sans", 8, "bold"),
        state=tk.DISABLED,
    )
    panel._simulate_button.pack(side=tk.RIGHT, padx=(4, 8), pady=3)
    panel._cancel_route_button = tk.Button(
        guidance,
        text="End route",
        command=panel._cancel_route,
        bg=ui.control_background,
        fg=ui.accent_danger,
        activebackground=ui.control_active,
        activeforeground="#ffffff",
        relief=tk.FLAT,
        highlightthickness=1,
        highlightbackground=ui.border,
        font=("Sans", 8, "bold"),
        state=tk.DISABLED,
    )
    panel._cancel_route_button.pack(side=tk.RIGHT, padx=(4, 2), pady=3)
    tk.Label(
        guidance,
        textvariable=panel._guidance_detail,
        bg=ui.surface,
        fg=ui.text_muted,
        font=("Sans", 8),
        anchor="e",
    ).pack(side=tk.RIGHT, padx=(6, 4), pady=4)

    body = tk.Frame(panel, bg=ui.background)
    body.grid(row=1, column=0, sticky="nsew")
    body.grid_rowconfigure(0, weight=1)
    body.grid_columnconfigure(0, weight=1)
    panel._map_host = tk.Frame(
        body, bg=ui.background, highlightthickness=1, highlightbackground=ui.border
    )
    panel._map_host.grid(row=0, column=0, sticky="nsew")
    if os.environ.get("ORC_NO_NATIVE_MAP") == "1" or os.environ.get("ORC_NO_OPENGL") == "1":
        MapDisabledPlaceholder(panel._map_host, panel._theme_bundle)
    panel._loading_cover = tk.Label(body, text="Loading Terrain…", bg=ui.background, fg=ui.text)
    panel._loading_cover.grid(row=0, column=0, sticky="nsew")
    panel._loading_cover.grid_remove()
    panel._map_retry_button = tk.Button(
        body,
        text="RETRY MAP",
        command=panel._map_platform.request_retry if panel._map_platform is not None else None,
        bg=ui.control_background,
        fg=ui.control_text,
        activebackground=ui.control_active,
        relief=tk.FLAT,
        bd=0,
        font=("Sans", 11, "bold"),
        padx=16,
        pady=10,
    )
    panel._map_host.bind("<Configure>", panel._log_map_allocation, add="+")
    if panel._experience_handler is not None:
        from frontends.tk.navigation_experience_controls import NavigationExperienceControls

        panel._experience_controls = NavigationExperienceControls(
            bar,
            drawer_parent=body,
            drawer_row=0,
            drawer_column=1,
            handler=panel._experience_handler,
            theme=panel._theme_bundle,
            on_open=lambda: panel.set_navigation_drawer_visible(True),
            on_close=lambda: panel.set_navigation_drawer_visible(False),
        )
        panel._experience_controls.pack(fill=tk.X, expand=True)
        panel._build_radar_controls(panel._experience_controls.overlay_frame)
    else:
        panel._build_radar_controls(bar)

    _build_map_controls(panel, body)


def _build_map_controls(panel, body: tk.Frame) -> None:
    """Build the camera and layer pages in the existing map overlay."""
    base = panel._theme_bundle.ui
    ui = base
    if max(body.winfo_rgb(base.background)) <= 32767:
        # Match the aircraft rail in dark mode and retain the configured light palette.
        ui = replace(
            base,
            surface="#07141f",
            surface_alt="#0b202d",
            border="#365466",
            text="#f1f5f9",
            text_muted="#a9c4d4",
            accent_primary="#00bfff",
            control_background="#152936",
            control_active="#12445b",
            control_text="#f1f5f9",
        )
    panel._drawer_theme = ui
    panel._map_controls_handle = tk.Button(
        body,
        text="CONTROLS ›",
        command=panel._toggle_map_controls_drawer,
        bg=ui.control_background,
        fg=ui.accent_primary,
        activebackground=ui.control_active,
        activeforeground="#ffffff",
        relief=tk.FLAT,
        bd=0,
        highlightthickness=0,
        font=("Sans", 9, "bold"),
        cursor="hand2",
    )
    controls = tk.Frame(body, bg=base.background, width=224)
    controls.pack_propagate(False)
    panel._map_controls = panel._native_camera_controls = controls
    outline = tk.Canvas(controls, bg=base.background, bd=0, highlightthickness=0)
    outline.place(relwidth=1, relheight=1)

    def draw_outline(event):
        right, bottom = event.width - 2, event.height - 2
        radius = 14
        outline.delete("outline")
        outline.create_polygon(
            radius,
            1,
            right - radius,
            1,
            right,
            1,
            right,
            radius,
            right,
            bottom - radius,
            right,
            bottom,
            right - radius,
            bottom,
            radius,
            bottom,
            1,
            bottom,
            1,
            bottom - radius,
            1,
            radius,
            1,
            1,
            smooth=True,
            fill=ui.surface,
            outline=ui.accent_primary,
            width=2,
            tags="outline",
        )

    outline.bind("<Configure>", draw_outline)
    header = tk.Frame(controls, bg=ui.surface)
    header.pack(fill=tk.X, padx=8, pady=(6, 1))
    tk.Label(
        header,
        text="Navigation Controls",
        anchor="w",
        bg=ui.surface,
        fg=ui.text,
        font=("Sans", -14, "bold"),
    ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(3, 4))
    panel._map_controls_toggle = panel._control(
        header, "×", panel._toggle_map_controls_drawer, ui.accent_primary
    )
    panel._map_controls_toggle.configure(
        font=("Sans", -20, "bold"),
        width=3,
        height=1,
        pady=7,
    )
    panel._map_controls_toggle.pack(side=tk.RIGHT)
    panel._add_tooltip(panel._map_controls_toggle, "Hide navigation controls")
    rail = tk.Frame(controls, bg=ui.surface)
    panel._map_controls_rail = rail
    rail.grid_rowconfigure(0, weight=1)
    rail.grid_columnconfigure(0, weight=1)
    pages = {name: tk.Frame(rail, bg=ui.surface) for name in ("camera", "layers", "terrain")}
    panel._map_control_pages = pages
    panel._map_controls_page = "camera"
    content = pages["camera"]
    content.grid_columnconfigure(0, weight=1)
    for row, weight in enumerate((2, 3, 2, 2)):
        content.grid_rowconfigure(row, weight=weight)
    drawer_buttons = []
    drawer_groups = []

    def button(parent, text, command, row, column, accent=ui.control_text, *, icon=False, span=1):
        widget = panel._control(parent, text, command, accent)
        widget.grid(row=row, column=column, columnspan=span, sticky="nsew", padx=2, pady=1)
        drawer_buttons.append((widget, icon))
        return widget

    def card(row, columns, *, gap=5):
        frame = tk.Frame(
            content,
            bg=ui.surface_alt,
            highlightthickness=1,
            highlightbackground=ui.border,
        )
        frame.grid(row=row, column=0, sticky="nsew", pady=(0, gap))
        for column in range(columns):
            frame.grid_columnconfigure(column, weight=1, uniform="camera")
        drawer_groups.append(frame)
        return frame

    def caption(parent, row, text):
        tk.Label(
            parent,
            text=text,
            bg=ui.surface_alt,
            fg=ui.text_muted,
            font=("Sans", -12, "bold"),
            anchor="w",
        ).grid(row=row, column=0, columnspan=3, sticky="ew", padx=6)

    orientation = card(0, 2)
    for row in range(2):
        orientation.grid_rowconfigure(row, weight=1, uniform="orientation")
    panel._follow_button = button(orientation, "Follow", panel._toggle_follow, 0, 0, span=2)
    panel._add_tooltip(panel._follow_button, "Toggle following the vehicle")
    north = button(orientation, "↑ North Up", panel._north_up, 1, 0)
    panel._add_tooltip(north, "Rotate north to the top (turns follow off)")
    recenter = button(orientation, "⌖ Recenter", panel._recenter, 1, 1)
    panel._add_tooltip(recenter, "Center on the vehicle and enable following")
    panel.set_follow_enabled(panel._follow_enabled)

    pan = card(1, 3)
    caption(pan, 0, "Pan")
    for row in (1, 2, 3):
        pan.grid_rowconfigure(row, weight=1, uniform="pan")
    for row, column, label, up, right, direction in (
        (1, 1, "↑", 1, 0, "up"),
        (2, 0, "←", 0, -1, "left"),
        (2, 2, "→", 0, 1, "right"),
        (3, 1, "↓", -1, 0, "down"),
    ):
        widget = button(
            pan,
            label,
            lambda u=up, r=right: panel._pan(u, r),
            row,
            column,
            ui.accent_primary,
            icon=True,
        )
        panel._add_tooltip(widget, f"Pan the map {direction} on screen (turns follow off)")
    if panel.__dict__.get("_observe_camera") is not None:
        for column, label, degrees in ((0, "↶", -15), (2, "↷", 15)):
            widget = button(
                pan,
                label,
                lambda d=degrees: panel._rotate_native(d),
                3,
                column,
                ui.accent_primary,
                icon=True,
            )
            panel._add_tooltip(widget, "Rotate map 15 degrees")

    view = card(2, 3)
    caption(view, 0, "Zoom")
    caption(view, 2, "Tilt")
    for row in (1, 3):
        view.grid_rowconfigure(row, weight=1, uniform="view")
    for column, label, delta, tooltip in ((0, "−", -1, "Zoom out"), (2, "+", 1, "Zoom in")):
        widget = button(
            view,
            label,
            lambda d=delta: panel._change_zoom(d),
            1,
            column,
            ui.accent_primary,
            icon=True,
        )
        panel._add_tooltip(widget, tooltip)
    readout = tk.Label(
        view,
        textvariable=panel._zoom_text,
        bg=ui.surface_alt,
        fg=ui.text,
        font=("Sans", -13, "bold"),
    )
    readout.grid(row=1, column=1, sticky="nsew")
    panel._add_tooltip(readout, "Current map zoom level")
    for column, label, delta, direction in ((0, "↘", -5, "Decrease"), (2, "↗", 5, "Increase")):
        widget = button(
            view,
            label,
            lambda d=delta: panel._change_pitch(d),
            3,
            column,
            ui.accent_primary,
            icon=True,
        )
        panel._add_tooltip(widget, f"{direction} map tilt (turns follow off)")
    dimension = button(view, "2D / 3D", panel._toggle_map_dimension, 3, 1)
    panel._add_tooltip(dimension, "Switch between overhead 2D and tilted 3D view")

    panel._layer_buttons = {}
    navigation = card(3, 2, gap=0)
    for row in (0, 1):
        navigation.grid_rowconfigure(row, weight=1, uniform="pages")
    button(navigation, "Layers ›", lambda: panel._show_map_controls_page("layers"), 0, 0)
    button(navigation, "Terrain ›", lambda: panel._show_map_controls_page("terrain"), 0, 1)
    if panel.__dict__.get("_observe_camera") is None:
        reset = button(navigation, "⟳ Reset view", panel._reset_map_view, 1, 0, span=2)
        panel._add_tooltip(reset, "Reset Terrain view; in Map mode recenter on the vehicle")

    def section(name, title, actions):
        page = pages[name]
        page.grid_columnconfigure(0, weight=1)
        page.grid_rowconfigure(2, weight=1)
        button(page, "‹ Back to controls", lambda: panel._show_map_controls_page("camera"), 0, 0)
        tk.Label(page, text=title, bg=ui.surface_alt, fg=ui.text, font=("Sans", 10, "bold")).grid(
            row=1, column=0, pady=2
        )
        items = tk.Frame(page, bg=ui.surface_alt)
        items.grid(row=2, column=0, sticky="nsew")
        drawer_groups.append(items)
        for row in range(2):
            items.grid_rowconfigure(row, weight=1)
        for column in range(2):
            items.grid_columnconfigure(column, weight=1, uniform="layers")
        for index, (action, label) in enumerate(actions):
            widget = button(
                items,
                label,
                lambda selected=action: panel._request_layer(selected),
                index // 2,
                index % 2,
            )
            widget.configure(state=tk.DISABLED)
            panel._add_tooltip(widget, "Requires an installed layer in Terrain mode")
            panel._layer_buttons[action] = widget

    section(
        "layers",
        "Layers",
        (
            (MapLayerAction.IMAGERY, "Imagery"),
            (MapLayerAction.BUILDINGS, "Buildings"),
            (MapLayerAction.ROADS, "Roads"),
            (MapLayerAction.PLACES, "Places"),
        ),
    )
    section(
        "terrain",
        "Terrain options",
        (
            (MapLayerAction.RELIEF, "Relief"),
            (MapLayerAction.HEIGHT, "Height 1×"),
            (MapLayerAction.CUES, "Terrain cues"),
            (MapLayerAction.GRID, "Grid"),
        ),
    )
    last_compact = None

    def fit_controls(_event):
        nonlocal last_compact
        compact = controls.winfo_height() < 450
        if compact == last_compact:
            return
        last_compact = compact
        for widget, icon in drawer_buttons:
            size = (18 if compact else 22) if icon else (12 if compact else 14)
            widget.configure(font=("Sans", -size, "bold"), pady=0)
        # Prevent hidden pages' requested sizes from setting the viewport size.
        for page in pages.values():
            page.grid_propagate(False)
        for group in drawer_groups:
            group.grid_propagate(False)

    rail.bind("<Configure>", fit_controls)
    panel._show_map_controls_page("camera")
    panel._apply_layer_controls(MapLayerControls(), False)

    panel.set_map_controls_drawer_state(panel._drawer_state)


def show_poi_card(panel, poi) -> None:
    """! @brief Present the requested place and its available actions in the navigation panel.
    @param panel ORC panel whose presentation is being composed or updated.
    @param poi Selected place and the metadata used to build its actions.
    """
    build_poi_card(panel, poi, tk)


def log_map_allocation(panel, _event=None) -> None:
    """! @brief Trace settled Tk geometry separately from the native viewport.
    @param panel ORC panel whose presentation is being composed or updated.
    @param _event Tk geometry or expose event triggering the allocation log.
    """
    logger = logging.getLogger("navigation.map.layout")
    if not logger.isEnabledFor(logging.DEBUG):
        return
    host = panel._map_host
    body = host.master
    event(
        logger,
        logging.DEBUG,
        "map.host_allocation",
        f"expanded={panel._drawer_state.expanded} "
        f"body={body.winfo_width()}x{body.winfo_height()} "
        f"host={host.winfo_width()}x{host.winfo_height()} "
        f"host_id={host.winfo_id()} "
        f"controls_manager={panel._map_controls.winfo_manager() or 'hidden'}",
    )
