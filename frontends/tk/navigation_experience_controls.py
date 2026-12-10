"""Shared touch-sized navigation bar and docked drawers beside native viewers."""

import tkinter as tk

from frontends.tk.android_app_catalog_rail import AndroidAppCatalogRail
from frontends.tk.navigation_rail_surface import (
    NAVIGATION_TOOLBAR_FONT,
    draw_rail_backdrop,
    navigation_rail_theme,
)
from frontends.tk.navigation_results_rail import NavigationResultsRail
from frontends.tk.navigation_view_preview import draw_view_preview
from ui import UiWidget
from ui.navigation.navigation_experience_if import (
    NavigationExperience,
    NavigationExperienceRequestHandlerIf,
    NavigationPlacesDrawerState,
)
from ui.navigation.poi_models import PoiCategory, TransitMode
from ui.navigation.waze_gesture_if import WazeGesture

_VIEW_COPY = {
    NavigationExperience.ROAD: ("Road Map", "Streets, routes, and nearby places"),
    NavigationExperience.WAZE: ("Waze", "Live traffic and navigation"),
    NavigationExperience.TERRAIN: ("3D Terrain", "Explore elevation and terrain"),
}


class NavigationExperienceControls(tk.Frame, UiWidget):
    def __init__(
        self,
        parent,
        *,
        drawer_parent,
        drawer_row,
        drawer_column,
        handler: NavigationExperienceRequestHandlerIf,
        theme,
        on_open=lambda: None,
        on_close=lambda: None,
        on_recenter=None,
    ):
        self._theme_bundle = theme
        self._app_rail = None
        self._ui = ui = theme.ui
        super().__init__(parent, bg=ui.surface_alt)
        self._handler = handler
        self._on_open = on_open
        self._on_close = on_close
        self._drawer_parent = drawer_parent
        self._drawer_row, self._drawer_column = drawer_row, drawer_column
        self._drawer_kind = self._last_state = None
        self._places_state = NavigationPlacesDrawerState()
        self._poll_job, self._surface_loading = None, False
        toolbar = tk.Frame(self, bg=ui.surface_alt)
        toolbar.pack(fill=tk.X)
        for text, key in (("⌂ Home", "home"), ("▣ Work", "work")):
            self._button(
                toolbar, text, lambda key=key: handler.request_saved_destination(key)
            ).pack(side=tk.LEFT, padx=(0, 4), pady=3)
        self.places_button = self._button(toolbar, "Places ▾", handler.request_places)
        self.places_button.pack(side=tk.LEFT, padx=2, pady=3)
        right = tk.Frame(toolbar, bg=ui.surface_alt)
        right.pack(side=tk.RIGHT, padx=4)
        self.views_button = self._button(right, "Views", lambda: self.toggle_drawer("views"))
        self.views_button.pack(fill=tk.X, pady=3)
        self.gestures_button = self._button(
            right, "Waze Controls ▾", lambda: self.toggle_drawer("gestures")
        )
        self.recenter_button = None
        if on_recenter is not None:
            self.recenter_button = self._button(toolbar, "⌖", on_recenter)
            self.recenter_button.configure(fg=ui.accent_primary, font=("Sans", 14, "bold"))
            self.recenter_button.pack(side=tk.RIGHT, padx=(2, 4), pady=3)
        self._loading_label = tk.Label(
            self,
            text="Loading Waze…",
            bg=ui.surface_alt,
            fg=ui.accent_primary,
            font=("Sans", 12, "bold"),
            pady=6,
        )
        self._drawer = tk.Frame(drawer_parent, bg=ui.surface)
        self._rail_ui = navigation_rail_theme(self._drawer, ui)
        rail = self._rail_ui
        self._drawer.grid_propagate(False)
        self._drawer.pack_propagate(False)
        self._paint_drawer_backdrop = draw_rail_backdrop(self._drawer, lambda: self._rail_ui)
        header = tk.Frame(self._drawer, bg=rail.surface)
        header.pack(fill=tk.X, padx=9, pady=(7, 1))
        self._title = tk.Label(header, bg=rail.surface, fg=rail.text, font=("Sans", 13, "bold"))
        self._button(header, "×", self.close_drawer).pack(side=tk.RIGHT, padx=4)
        self._title.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=10, pady=8)
        self._canvas = tk.Canvas(self._drawer, bg=rail.surface, highlightthickness=0)
        self._canvas.pack(fill=tk.BOTH, expand=True, padx=7, pady=(0, 7))
        self._content = tk.Frame(self._canvas, bg=rail.surface)
        window = self._canvas.create_window(0, 0, window=self._content, anchor="nw")
        self._canvas.bind(
            "<Configure>", lambda e: self._canvas.itemconfigure(window, width=e.width)
        )
        self._content.bind(
            "<Configure>", lambda e: self._canvas.configure(scrollregion=self._canvas.bbox("all"))
        )
        self._views = tk.Frame(self._content, bg=rail.surface)
        self._cards, self._previews = {}, {}
        self._compact_previews = False
        for experience, (title, detail) in _VIEW_COPY.items():
            card = self._button(
                self._views, title + "\n" + detail, lambda value=experience: self._select(value)
            )
            card.configure(
                anchor="w",
                justify=tk.LEFT,
                pady=10,
                font=("Sans", 11, "bold"),
                highlightthickness=2,
                highlightbackground=rail.border,
                highlightcolor=rail.accent_primary,
                disabledforeground=rail.text_muted,
                wraplength=220,
            )
            self._previews[experience] = draw_view_preview(self, experience, compact=False)
            card.configure(image=self._previews[experience], compound=tk.LEFT)
            card.pack(fill=tk.X, padx=4, pady=4)
            card.bind(
                "<Configure>", lambda e: e.widget.configure(wraplength=max(90, e.width - 100))
            )
            self._cards[experience] = card
        self._close_waze_button = self._button(self._views, "CLOSE WAZE", self._close_waze)
        self.overlay_frame = tk.Frame(toolbar, bg=ui.surface_alt)
        self.overlay_frame.pack(side=tk.LEFT, expand=True, padx=4)
        self._places = tk.Frame(self._content, bg=rail.surface)
        categories = tk.Frame(self._places, bg=rail.surface)
        categories.pack(fill=tk.X, padx=8)
        categories.columnconfigure((0, 1), weight=1)
        for index, (label, category) in enumerate(
            (
                ("◉  Food", PoiCategory.FOOD),
                ("◈  Fuel", PoiCategory.FUEL),
                ("▦  Groceries", PoiCategory.GROCERY),
                ("▤  Transit", PoiCategory.TRANSIT),
            )
        ):
            tile = self._place_button(
                categories, label, lambda value=category: handler.request_search_places(value)
            )
            tile.grid(row=index // 2, column=index % 2, sticky="ew", padx=2, pady=3)
        transit = tk.Menubutton(
            self._places,
            text="Transit filters ▾",
            bg=rail.control_background,
            fg=rail.text,
            font=NAVIGATION_TOOLBAR_FONT,
            highlightthickness=1,
            highlightbackground=rail.border,
            highlightcolor=rail.accent_primary,
            pady=8,
        )
        menu = tk.Menu(transit, tearoff=False, bg=ui.control_background, fg=ui.text)
        for title, mode in (
            ("All transit", TransitMode.ALL),
            ("Bus", TransitMode.BUS),
            ("Rail", TransitMode.RAIL),
            ("Tram / Subway", TransitMode.TRAM_SUBWAY),
        ):
            menu.add_command(
                label=title,
                command=lambda value=mode: handler.request_search_places(
                    PoiCategory.TRANSIT, value
                ),
            )
        transit.configure(menu=menu)
        transit.pack(fill=tk.X, padx=10, pady=3)
        if handler.state.android_app_catalog_available:
            self._place_button(
                self._places, "Android apps", self._show_app_rail
            ).pack(fill=tk.X, padx=10, pady=3)
        self._place_button(self._places, "Clear results", handler.request_clear_places).pack(
            fill=tk.X, padx=10, pady=3
        )
        self._status = tk.Label(
            self._places,
            bg=rail.surface_alt,
            fg=rail.text,
            padx=8,
            pady=6,
            wraplength=220,
            justify=tk.LEFT,
            anchor="w",
        )
        self._status.pack(fill=tk.X, padx=12, pady=8)
        self._results_dismissed = False
        self._results_rail = NavigationResultsRail(
            drawer_parent, rail, self._hide_results, handler.request_select_place
        )
        self._results = self._results_rail.results
        self._gestures = tk.Frame(self._content, bg=ui.surface_alt)
        tk.Label(
            self._gestures,
            text="Move the view",
            bg=ui.surface_alt,
            fg=ui.text,
            font=("Sans", 12, "bold"),
        ).pack(pady=8)
        arrows = tk.Frame(self._gestures, bg=ui.surface_alt)
        arrows.pack(fill=tk.X, padx=10)
        arrows.columnconfigure((0, 1, 2), weight=1)
        self._gesture_buttons = {}
        for text, action, row, col in (
            ("↑", WazeGesture.PAN_UP, 0, 1),
            ("←", WazeGesture.PAN_LEFT, 1, 0),
            ("→", WazeGesture.PAN_RIGHT, 1, 2),
            ("↓", WazeGesture.PAN_DOWN, 2, 1),
        ):
            button = self._button(
                arrows, text, lambda value=action: handler.request_waze_gesture(value)
            )
            button.configure(font=("Sans", 18, "bold"), pady=8)
            button.grid(row=row, column=col, sticky="ew", padx=2, pady=2)
            self._gesture_buttons[action] = button
        zoom = tk.Frame(self._gestures, bg=ui.surface_alt)
        zoom.pack(fill=tk.X, padx=10, pady=10)
        zoom.columnconfigure((0, 1), weight=1)
        for column, (text, action) in enumerate(
            (("ZOOM +", WazeGesture.ZOOM_IN), ("ZOOM −", WazeGesture.ZOOM_OUT))
        ):
            button = self._button(
                zoom, text, lambda value=action: handler.request_waze_gesture(value)
            )
            button.grid(row=0, column=column, sticky="ew", padx=2)
            self._gesture_buttons[action] = button
        self._gesture_status = tk.Label(
            self._gestures, bg=ui.surface_alt, fg=ui.text_muted, wraplength=210, justify=tk.LEFT
        )
        self._gesture_status.pack(fill=tk.X, padx=12, pady=8)
        tk.Label(
            self._gestures,
            text="Use with Waze’s map visible.\nWaze may resume automatic following.",
            bg=ui.surface_alt,
            fg=ui.text_muted,
            wraplength=210,
            justify=tk.LEFT,
        ).pack(padx=12, pady=8)
        self._drag_origin = None
        self._dragging = False
        self._scroll_tag = f"NavigationScroll:{id(self)}"
        for sequence, callback in (
            ("<ButtonPress-1>", self._scroll_press),
            ("<B1-Motion>", self._scroll_drag),
            ("<ButtonRelease-1>", self._scroll_release),
            ("<MouseWheel>", self._scroll_wheel),
            ("<Button-4>", self._scroll_wheel),
            ("<Button-5>", self._scroll_wheel),
        ):
            self._canvas.bind_class(self._scroll_tag, sequence, callback)
        self._bind_scroll(self._canvas)
        self._bind_scroll(self._results_rail.canvas)
        self.set_places_state(self._places_state)
        self.bind("<Destroy>", self._destroyed, add="+")
        self._poll()

    def _bind_scroll(self, widget):
        tags = widget.bindtags()
        if self._scroll_tag not in tags:
            widget.bindtags((self._scroll_tag,) + tags)
        for child in widget.winfo_children():
            self._bind_scroll(child)

    def _scroll_canvas(self, event):
        widget = getattr(event, "widget", None)
        while widget is not None:
            if widget is self._results_rail.canvas:
                return widget
            widget = getattr(widget, "master", None)
        return self._canvas

    def _scroll_press(self, event):
        self._drag_origin = event.y_root
        self._dragging = False
        self._scroll_canvas(event).scan_mark(0, event.y_root)

    def _scroll_drag(self, event):
        if self._drag_origin is None:
            return
        if abs(event.y_root - self._drag_origin) > 8:
            self._dragging = True
        if self._dragging:
            self._scroll_canvas(event).scan_dragto(0, event.y_root, gain=1)
            return "break"

    def _scroll_release(self, event):
        self._drag_origin = None
        if self._dragging:
            self._dragging = False
            # Cancel the pressed appearance without invoking a dragged button.
            if isinstance(event.widget, tk.Button):
                event.widget.configure(relief=tk.FLAT, state=tk.NORMAL)
            return "break"

    def _scroll_wheel(self, event):
        direction = -1 if event.num == 4 or getattr(event, "delta", 0) > 0 else 1
        self._scroll_canvas(event).yview_scroll(direction, "units")
        return "break"

    def _button(self, parent, text, command):
        ui = self._ui
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=ui.control_background,
            fg=ui.control_text,
            activebackground=ui.control_active,
            activeforeground=ui.text,
            relief=tk.FLAT,
            bd=0,
            highlightthickness=0,
            font=NAVIGATION_TOOLBAR_FONT,
            padx=10,
            pady=9,
            cursor="hand2",
        )

    def _place_button(self, parent, text, command):
        button = self._button(parent, text, command)
        rail = self._rail_ui
        button.configure(
            bg=rail.control_background,
            fg=rail.control_text,
            activebackground=rail.control_active,
            activeforeground=rail.text,
            highlightthickness=1,
            highlightbackground=rail.border,
            highlightcolor=rail.accent_primary,
        )
        return button

    def _poll(self):
        state = self._handler.state
        if state != self._last_state:
            self._last_state = state
            for experience, card in self._cards.items():
                available = (
                    state.waze_available
                    if experience is NavigationExperience.WAZE
                    else state.terrain_available
                    if experience is NavigationExperience.TERRAIN
                    else True
                )
                selected = state.selected is experience
                title, detail = _VIEW_COPY[experience]
                if experience is NavigationExperience.WAZE and state.waze_running:
                    detail = "Resume navigation"
                if not available:
                    detail = "Not available on this device"
                card.configure(
                    text=("✓  " if selected else "") + title + "\n" + detail,
                    highlightbackground=self._rail_ui.accent_primary
                    if selected
                    else self._rail_ui.border,
                    bg=self._rail_ui.control_active
                    if selected
                    else self._rail_ui.control_background,
                    fg=self._rail_ui.control_text,
                    activebackground=self._rail_ui.control_active,
                    activeforeground=self._rail_ui.control_text,
                    state=tk.NORMAL if available and not state.busy else tk.DISABLED,
                )
            self.views_button.configure(text=f"Views · {_VIEW_COPY[state.selected][0]}")
            self._render_loading()
            if state.waze_running:
                self._close_waze_button.pack(fill=tk.X, padx=8, pady=6)
                self._close_waze_button.configure(state=tk.DISABLED if state.busy else tk.NORMAL)
            else:
                self._close_waze_button.pack_forget()
            if state.waze_gestures_supported and state.selected is NavigationExperience.WAZE:
                self.gestures_button.pack(fill=tk.X, pady=(0, 3))
            else:
                self.gestures_button.pack_forget()
                if self._drawer_kind == "gestures":
                    self.close_drawer()
            self.gestures_button.configure(
                state=tk.NORMAL if state.waze_gestures_available and not state.busy else tk.DISABLED
            )
            for button in self._gesture_buttons.values():
                button.configure(
                    state=tk.NORMAL
                    if state.waze_gestures_available
                    and not state.waze_gesture_busy
                    and not state.busy
                    else tk.DISABLED
                )
            self._gesture_status.configure(text=state.waze_gesture_status)
        self._poll_job = self.after(500, self._poll)

    def set_surface_loading(self, loading: bool):
        """Present native viewer attachment separately from the app launch worker."""
        self._surface_loading = loading
        self._render_loading()

    def _render_loading(self):
        if self._surface_loading or (
            self._last_state is not None and self._last_state.waze_loading
        ):
            self._loading_label.pack(fill=tk.X)
        else:
            self._loading_label.pack_forget()

    def toggle_drawer(self, kind):
        if self._drawer_kind == kind:
            self.close_drawer()
            return
        self.show_drawer(kind)

    def show_drawer(self, kind):
        if self._drawer_kind is not None and self._drawer_kind != kind:
            self._on_close()
        self._on_open()
        self._drawer_kind = kind
        if kind != "places":
            self._close_app_rail()
        self._views.pack_forget()
        self._places.pack_forget()
        self._gestures.pack_forget()
        {"views": self._views, "places": self._places, "gestures": self._gestures}[kind].pack(
            fill=tk.BOTH, expand=True
        )
        self._title.configure(
            text={
                "views": "Navigation views",
                "places": "Places nearby",
                "gestures": "Waze controls",
            }[kind]
        )
        width = max(230, min(310, int(self._drawer_parent.winfo_width() * 0.42)))
        self._drawer_parent.update_idletasks()
        x, y, _, height = self._drawer_parent.grid_bbox(
            0, self._drawer_row, self._drawer_column - 1, self._drawer_row
        )
        compact = self.winfo_toplevel().winfo_height() <= 520
        if kind == "views" and compact != self._compact_previews:
            self._compact_previews = compact
            for experience, card in self._cards.items():
                preview = draw_view_preview(self, experience, compact=compact)
                card.configure(image=preview, pady=7 if compact else 10)
                self._previews[experience] = preview
        left = kind == "places"
        self._drawer.place(
            relx=0.0 if left else 1.0,
            x=x if left else 0,
            y=y,
            anchor="nw" if left else "ne",
            width=width,
            height=max(1, height),
        )
        self._drawer.lift()
        self._canvas.yview_moveto(0)
        self._place_results_rail()

    def close_drawer(self):
        self._on_close()
        self._drawer_kind = None
        self._close_app_rail()
        self._drawer.place_forget()
        self._results_rail.place_forget()

    def set_theme(self, theme):
        self._theme_bundle = theme
        self._close_app_rail()
        self._ui = ui = theme.ui
        self._rail_ui = rail = navigation_rail_theme(self._drawer, ui)

        def repaint(widget, ui=ui):
            if isinstance(widget, (tk.Frame, tk.Canvas, tk.Label)):
                widget.configure(bg=ui.surface_alt)
                if isinstance(widget, tk.Label):
                    widget.configure(fg=ui.text)
            elif isinstance(widget, (tk.Button, tk.Menubutton, tk.Menu)):
                widget.configure(
                    bg=ui.control_background,
                    fg=ui.control_text,
                    activebackground=ui.control_active,
                )
                if not isinstance(widget, tk.Menu) and widget.cget("highlightthickness"):
                    widget.configure(
                        highlightbackground=ui.border, highlightcolor=ui.accent_primary
                    )
            for child in widget.winfo_children():
                repaint(child, ui)

        repaint(self)
        repaint(self._drawer)
        for surface in (
            self._drawer,
            self._title.master,
            self._title,
            self._canvas,
            self._content,
            self._views,
        ):
            surface.configure(bg=rail.surface)
        self._title.configure(fg=rail.text)
        self._paint_drawer_backdrop()
        repaint(self._places, rail)
        self._results_rail.set_theme(rail)
        repaint(self._results_rail, rail)
        self._status.configure(bg=rail.surface_alt, fg=rail.text)
        for card in self._cards.values():
            card.configure(highlightcolor=rail.accent_primary, disabledforeground=rail.text_muted)
        self._last_state = None
        self.after_cancel(self._poll_job)
        self._poll()

    def _select(self, experience):
        self.close_drawer()
        self._handler.request_experience(experience)

    def _close_waze(self):
        self.close_drawer()
        self._handler.request_close_waze()

    @property
    def places_state(self) -> NavigationPlacesDrawerState:
        return self._places_state

    @property
    def places_visible(self) -> bool:
        return self._drawer_kind == "places"

    def set_places_state(self, state: NavigationPlacesDrawerState):
        self._places_state = state
        self._status.configure(text=state.status)
        if not state.places:
            self._results_dismissed = False
        self._results_rail.render(state.places)
        self._bind_scroll(self._results)
        self._place_results_rail()

    def _hide_results(self):
        self._results_dismissed = True
        self._results_rail.place_forget()

    def _show_app_rail(self):
        if self._app_rail is not None:
            self._close_app_rail()
            self._place_results_rail()
            return
        requests = self._handler.request_android_app_catalog()
        if requests is not None:
            self._app_rail = AndroidAppCatalogRail(
                self._drawer_parent, requests, self._theme_bundle, self._back_from_apps
            )
            self._place_results_rail()

    def _close_app_rail(self):
        if self._app_rail is not None:
            self._app_rail.destroy()
            self._app_rail = None

    def _back_from_apps(self):
        self._close_app_rail()
        self._place_results_rail()

    def _place_results_rail(self):
        self._results_rail.place_forget()
        if self._drawer_kind != "places":
            return
        rail = self._app_rail
        if rail is None and self._places_state.places and not self._results_dismissed:
            rail = self._results_rail
        if rail is None:
            return
        geometry = self._drawer.place_info()
        width = int(geometry["width"])
        x = int(geometry["x"])
        dual = self._drawer_parent.winfo_width() - 2 * width >= 420
        rail.place(
            x=x + width if dual else x,
            y=int(geometry["y"]),
            width=width,
            height=int(geometry["height"]),
        )
        rail.lift()

    def _destroyed(self, event):
        if event.widget is self:
            if self._poll_job is not None:
                self.after_cancel(self._poll_job)
                self._poll_job = None
            for sequence in (
                "<ButtonPress-1>",
                "<B1-Motion>",
                "<ButtonRelease-1>",
                "<MouseWheel>",
                "<Button-4>",
                "<Button-5>",
            ):
                self._canvas.unbind_class(self._scroll_tag, sequence)
            try:
                self._close_app_rail()
                self._drawer.destroy()
                self._results_rail.destroy()
            finally:
                # Tcl widget destruction does not drop Python PhotoImage objects.
                # Release them on this thread even if callbacks retain the frame.
                self._previews.clear()
