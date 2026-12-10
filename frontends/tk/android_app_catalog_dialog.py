# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Present installed Android app tiles and a secondary Play Store picker."""

import base64
import tkinter as tk

from ui import UiWidget
from ui.navigation.android_app_catalog_if import (
    AndroidAppCatalogRequestHandlerIf,
    AndroidAppChoice,
    AndroidAppGroup,
)
from ui.theme import ThemeBundle


class AndroidAppCatalogDialog(tk.Toplevel, UiWidget):
    """Launch an installed app or select one to install through Google Play."""

    def __init__(
        self,
        parent: tk.Misc,
        requests: AndroidAppCatalogRequestHandlerIf,
        theme: ThemeBundle,
    ) -> None:
        super().__init__(parent)
        self.title("Android apps")
        self.transient(parent.winfo_toplevel())
        self.configure(bg=theme.ui.surface)
        self._requests = requests
        self._choices: tuple[AndroidAppChoice, ...] = ()
        self._busy = False
        self._store_mode = False
        self._generation = 0
        self._group = AndroidAppGroup.FOOD
        self._theme = theme.ui
        tabs = tk.Frame(self, bg=theme.ui.surface)
        tabs.pack(fill=tk.X, padx=12, pady=8)
        for label, group in (
            ("Food & Drink", AndroidAppGroup.FOOD),
            ("Public Transportation", AndroidAppGroup.TRANSIT),
        ):
            button = tk.Button(tabs, text=label, command=lambda key=group: self._select(key))
            button.pack(side=tk.LEFT, padx=4)
        body = tk.Frame(self, bg=theme.ui.surface)
        body.pack(fill=tk.BOTH, expand=True, padx=16)
        self._grid = tk.Frame(body, bg=theme.ui.surface)
        self._list = tk.Listbox(
            body,
            height=6,
            exportselection=False,
            bg=theme.ui.surface_alt,
            fg=theme.ui.text,
            selectbackground=theme.ui.control_active,
            selectforeground=theme.ui.control_text,
            font=("Sans", 13),
            activestyle="none",
        )
        self._list.bind("<<ListboxSelect>>", self._update_button)
        self._list.bind("<Return>", self._open)
        self._mode = tk.Button(self, text="Get Android apps", command=self._toggle_mode)
        self._mode.pack(pady=6)
        self._status = tk.StringVar(master=self, value="")
        tk.Label(
            self,
            textvariable=self._status,
            bg=theme.ui.surface,
            fg=theme.ui.text,
            wraplength=330,
            justify=tk.LEFT,
        ).pack(fill=tk.X, padx=16, pady=6)
        self._submit = tk.Button(self, text="Open in Google Play", command=self._open)
        self.bind("<Escape>", lambda _event: self.destroy())
        self._select(AndroidAppGroup.FOOD)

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
        for column in range(3):
            self._grid.columnconfigure(column, weight=1, uniform="apps")
        for index, choice in enumerate(choices):
            button = tk.Button(
                self._grid,
                text=choice.name,
                compound=tk.TOP,
                wraplength=100,
                padx=8,
                pady=8,
                bg=self._theme.control_background,
                fg=self._theme.text,
                command=lambda app_id=choice.app_id: self._open_installed(app_id),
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
            button.grid(row=index // 3, column=index % 3, sticky="nsew", padx=4, pady=4)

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
            self.destroy()
            return
        self._busy = False
        self._status.set(error)
        self._update_button()
