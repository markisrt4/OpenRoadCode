# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Present installed Android app tiles and a secondary Play Store picker."""

import base64
import tkinter as tk
from collections.abc import Callable

from frontends.tk.navigation_rail_surface import navigation_rail_theme
from ui import UiWidget
from ui.navigation.android_app_catalog_if import (
    AndroidAppCatalogRequestHandlerIf,
    AndroidAppChoice,
    AndroidAppGroup,
)
from ui.theme import ThemeBundle


class AndroidAppCatalogRail(tk.Frame, UiWidget):
    """Launch an installed app or select one to install through Google Play."""

    def __init__(
        self,
        parent: tk.Misc,
        requests: AndroidAppCatalogRequestHandlerIf,
        theme: ThemeBundle,
        close: Callable[[], None],
    ) -> None:
        super().__init__(parent)
        self.pack_propagate(False)
        self._close = close
        rail = navigation_rail_theme(self, theme.ui)
        self.configure(bg=rail.surface, highlightthickness=1, highlightbackground=rail.border)
        self._requests = requests
        self._choices: tuple[AndroidAppChoice, ...] = ()
        self._busy = False
        self._store_mode = False
        self._generation = 0
        self._group = AndroidAppGroup.FOOD
        self._theme = rail
        header = tk.Frame(self, bg=rail.surface)
        header.pack(fill=tk.X, padx=8, pady=4)
        tk.Label(
            header, text="Android apps", bg=rail.surface, fg=rail.text, font=("Sans", 13, "bold")
        ).pack(side=tk.LEFT)
        self._button(header, "×", close).pack(side=tk.RIGHT)
        tabs = tk.Frame(self, bg=rail.surface)
        tabs.pack(fill=tk.X, padx=8, pady=4)
        for label, group in (
            ("Food & Drink", AndroidAppGroup.FOOD),
            ("Public Transportation", AndroidAppGroup.TRANSIT),
        ):
            button = self._button(tabs, label, lambda key=group: self._select(key))
            button.pack(fill=tk.X, pady=2)
        body = tk.Frame(self, bg=rail.surface)
        body.pack(fill=tk.BOTH, expand=True, padx=8)
        self._grid = tk.Frame(body, bg=rail.surface)
        self._list = tk.Listbox(
            body,
            height=6,
            exportselection=False,
            bg=rail.surface_alt,
            fg=rail.text,
            selectbackground=rail.control_active,
            selectforeground=rail.control_text,
            font=("Sans", 13),
            activestyle="none",
        )
        self._list.bind("<<ListboxSelect>>", self._update_button)
        self._list.bind("<Return>", self._open)
        self._mode = self._button(self, "Get Android apps", self._toggle_mode)
        self._mode.pack(pady=6)
        self._status = tk.StringVar(master=self, value="")
        tk.Label(
            self,
            textvariable=self._status,
            bg=rail.surface,
            fg=rail.text,
            wraplength=330,
            justify=tk.LEFT,
        ).pack(fill=tk.X, padx=16, pady=6)
        self._submit = self._button(self, "Open in Google Play", self._open)
        self.bind("<Escape>", lambda _event: self._close())
        self._select(AndroidAppGroup.FOOD)

    def _button(self, parent, label, action, **options):
        theme = self._theme
        return tk.Button(
            parent,
            text=label,
            command=action,
            bg=theme.control_background,
            fg=theme.control_text,
            activebackground=theme.control_active,
            activeforeground=theme.text,
            highlightthickness=1,
            highlightbackground=theme.border,
            highlightcolor=theme.accent_primary,
            relief=tk.FLAT,
            bd=0,
            padx=8,
            pady=8,
            **options,
        )

    def _toggle_mode(self) -> None:
        if self._busy:
            return
        self._store_mode = not self._store_mode
        self._select(self._group)

    def _select(self, group: AndroidAppGroup) -> None:
        if self._busy:
            return
        self._group = group
        self._generation += 1
        generation = self._generation
        self._status.set("")
        for child in self._grid.winfo_children():
            child.destroy()
        if self._store_mode:
            self._grid.pack_forget()
            self._list.pack(fill=tk.BOTH, expand=True)
            self._submit.pack(pady=(0, 10))
            self._mode.configure(text="Back to installed apps")
            self._choices = self._requests.choices(group)
            self._list.delete(0, tk.END)
            for choice in self._choices:
                self._list.insert(tk.END, choice.name)
            if self._choices:
                self._list.selection_set(0)
            self._list.focus_set()
            self._update_button()
            return

        self._list.pack_forget()
        self._submit.pack_forget()
        self._grid.pack(fill=tk.BOTH, expand=True)
        self._mode.configure(text="Get Android apps")
        self._status.set("Checking installed apps…")
        self._requests.request_installed(
            group, lambda choices, error: self._show_apps(generation, choices, error)
        )

    def _show_apps(
        self, generation: int, choices: tuple[AndroidAppChoice, ...], error: str | None
    ) -> None:
        if not self.winfo_exists() or self._generation != generation:
            return
        self._status.set(error or ("" if choices else "No catalog apps installed in this group."))
        for column in range(2):
            self._grid.columnconfigure(column, weight=1, uniform="apps")
        for index, choice in enumerate(choices):
            button = self._button(
                self._grid,
                choice.name,
                lambda app_id=choice.app_id: self._open_installed(app_id),
                compound=tk.TOP,
                wraplength=100,
            )
            if choice.icon is not None:
                try:
                    image = tk.PhotoImage(master=button, data=base64.b64encode(choice.icon.data))
                except tk.TclError:
                    image = None
                if image is not None:
                    button.configure(image=image)
                    button.bind("<Destroy>", lambda _event, keep=image: None)
            if not button.cget("image"):
                button.configure(text=f"{choice.name[:1]}\n{choice.name}")
            button.grid(row=index // 2, column=index % 2, sticky="nsew", padx=4, pady=4)

    def _open_installed(self, app_id: str) -> None:
        if self._busy:
            return
        self._busy = True
        self._status.set("Opening app…")
        self._requests.request_open_app(app_id, self._complete)

    def _update_button(self, _event: object = None) -> None:
        enabled = not self._busy and bool(self._list.curselection())
        self._submit.configure(state=tk.NORMAL if enabled else tk.DISABLED)

    def _open(self, _event: object = None) -> None:
        selection = self._list.curselection()
        if self._busy or not selection:
            return
        self._busy = True
        self._status.set("Opening Google Play…")
        self._update_button()
        self._requests.request_play_listing(self._choices[selection[0]].app_id, self._complete)

    def _complete(self, error: str | None) -> None:
        if not self.winfo_exists():
            return
        if error is None:
            self._close()
            return
        self._busy = False
        self._status.set(error)
        self._update_button()
