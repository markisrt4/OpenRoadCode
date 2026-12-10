# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

from collections.abc import Callable
from unittest.mock import Mock, patch

from controllers.poi.android_app_catalog_controller import AndroidAppCatalogController
from ui.navigation.android_app_catalog_if import AndroidAppGroup


def test_catalog_groups_contain_expected_options() -> None:
    controller = AndroidAppCatalogController(Mock(), Mock())
    food = controller.choices(AndroidAppGroup.FOOD)
    transit = controller.choices(AndroidAppGroup.TRANSIT)
    assert {app.app_id for app in food} == {"burger-king", "mcdonalds", "panera", "starbucks"}
    assert {app.app_id for app in transit} == {"moovit", "transit"}


def test_user_choice_dispatches_only_its_package() -> None:
    callbacks: list[Callable[[], None]] = []
    launcher, complete = Mock(), Mock()
    controller = AndroidAppCatalogController(launcher, callbacks.append)
    with patch("controllers.poi.android_app_catalog_controller.Thread") as thread:
        controller.request_play_listing("panera", complete)
        launcher.assert_not_called()
        worker = thread.call_args.kwargs
        worker["target"](*worker["args"])
    launcher.assert_called_once_with("com.panera.bread")
    complete.assert_not_called()
    callbacks.pop()()
    complete.assert_called_once_with(None)


def test_catalog_rejects_packages_outside_the_picker() -> None:
    launcher, complete = Mock(), Mock()
    controller = AndroidAppCatalogController(launcher, Mock())
    controller.request_play_listing("shell", complete)
    launcher.assert_not_called()
    complete.assert_called_once_with("Choose an app from the list.")


def test_shelf_lists_only_installed_catalog_apps_and_opens_them_directly() -> None:
    callbacks: list[Callable[[], None]] = []
    play, launch, complete = Mock(), Mock(), Mock()
    controller = AndroidAppCatalogController(
        play,
        callbacks.append,
        installed_packages=lambda: {"com.panera.bread", "com.unknown.app"},
        open_app=launch,
    )
    with patch("controllers.poi.android_app_catalog_controller.Thread") as thread:
        controller.request_installed(AndroidAppGroup.FOOD, complete)
        worker = thread.call_args.kwargs
        worker["target"]()
        callbacks.pop()()
        choices, error = complete.call_args.args
        assert error is None
        assert [choice.app_id for choice in choices] == ["panera"]
        assert choices[0].icon is not None

        controller.request_open_app("panera", complete)
        worker = thread.call_args.kwargs
        worker["target"](*worker["args"])
    launch.assert_called_once_with("com.panera.bread")
    play.assert_not_called()
