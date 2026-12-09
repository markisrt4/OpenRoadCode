# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Present a single-selection list of Android apps for Google Play."""

import tkinter as tk

from ui import UiWidget
from ui.navigation.android_app_catalog_if import (
    AndroidAppCatalogRequestHandlerIf,
    AndroidAppChoice,
    AndroidAppGroup,
)
from ui.theme import ThemeBundle


class AndroidAppCatalogDialog(tk.Toplevel, UiWidget):
    """Let the user choose a catalog entry and open it in Google Play."""

    def __init__(
        self,
        parent: tk.Misc,
        requests: AndroidAppCatalogRequestHandlerIf,
        theme: ThemeBundle,
    ) -> None:
        super().__init__(parent)
        self.title("Get Android apps")
        self.transient(parent.winfo_toplevel())
        self.configure(bg=theme.ui.surface)
        self._requests = requests
        self._choices: tuple[AndroidAppChoice, ...] = ()
        self._busy = False
        tabs = tk.Frame(self, bg=theme.ui.surface)
        tabs.pack(fill=tk.X, padx=12, pady=8)
        for label, group in (
            ("Food & Drink", AndroidAppGroup.FOOD),
            ("Public Transportation", AndroidAppGroup.TRANSIT),
        ):
            button = tk.Button(tabs, text=label, command=lambda key=group: self._select(key))
            button.pack(side=tk.LEFT, padx=4)
        self._list = tk.Listbox(
            self,
            height=6,
            exportselection=False,
            bg=theme.ui.surface_alt,
            fg=theme.ui.text,
            selectbackground=theme.ui.control_active,
            selectforeground=theme.ui.control_text,
            font=("Sans", 13),
            activestyle="none",
        )
        self._list.pack(fill=tk.BOTH, expand=True, padx=16)
        self._list.bind("<<ListboxSelect>>", self._update_button)
        self._list.bind("<Return>", self._open)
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
        self._submit.pack(pady=(0, 10))
        self.bind("<Escape>", lambda _event: self.destroy())
        self._select(AndroidAppGroup.FOOD)
        self._list.focus_set()

    def _select(self, group: AndroidAppGroup) -> None:
        if self._busy:
            return
        self._choices = self._requests.choices(group)
        self._status.set("")
        self._list.delete(0, tk.END)
        for choice in self._choices:
            self._list.insert(tk.END, choice.name)
        if self._choices:
            self._list.selection_set(0)
        self._update_button()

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
