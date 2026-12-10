# SPDX-License-Identifier: MIT

"""Regression coverage for startup details and splash teardown."""

from unittest.mock import Mock, patch

from frontends.tk.system.orc_startup_splash import OrcStartupSplash


def test_failure_details_stay_nonmodal_and_close_with_the_splash() -> None:
    root = Mock()
    root.after.return_value = "after#1"
    root.winfo_screenwidth.return_value = 1080
    root.winfo_screenheight.return_value = 720
    namespace = "frontends.tk.system.orc_startup_splash"
    with (
        patch(f"{namespace}.tk.Frame"),
        patch(f"{namespace}.tk.PhotoImage"),
        patch(f"{namespace}.tk.Label"),
        patch(f"{namespace}.ttk.Style"),
        patch(f"{namespace}.ttk.Progressbar"),
        patch(f"{namespace}.ttk.Label"),
        patch(f"{namespace}.ttk.Button") as button,
        patch(f"{namespace}.tk.Toplevel") as toplevel,
    ):
        splash = OrcStartupSplash(root)
        splash.show_failure("Startup failed")
        show_details = button.call_args_list[0].kwargs["command"]
        show_details()
        show_details()
        toplevel.assert_called_once_with(root)
        toplevel.return_value.grab_set.assert_not_called()
        root.wait_window.assert_not_called()
        root.after.call_args.args[1]()
        show_details()
        splash.close()

    root.after_cancel.assert_called_once_with("after#1")
    root.destroy.assert_called_once_with()
    toplevel.assert_called_once_with(root)
