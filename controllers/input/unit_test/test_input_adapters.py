# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

import unittest
from collections.abc import Iterator

from controllers.input.keyboard_input_adapter import KeyboardInputAdapter
from controllers.input.push_button_input_adapter import PushButtonInputAdapter
from hardware_io.buttons.push_button_callback_if import PushButtonCallbackIf
from hardware_io.buttons.push_button_if import PushButtonIf
from hardware_io.buttons.push_button_state import PushButtonState
from hardware_io.keyboard import KeyboardReaderIf
from hardware_io.keyboard.keyboard_reader_if import KeyCallback
from input_events import InputDeviceId, InputDeviceType, InputEvent, InputEventType
from input_events.input_handler_if import InputHandlerIf


class RecordingHandler(InputHandlerIf):
    def __init__(self) -> None:
        self.events: list[InputEvent] = []

    def handle_input_event(self, event: InputEvent) -> None:
        self.events.append(event)


class FakeKeyboard(KeyboardReaderIf):
    is_running = False
    device_path = None
    device_name = None
    callback: KeyCallback | None = None

    def open(self) -> None:
        pass

    def close(self) -> None:
        pass

    def read_keys(self) -> Iterator[str]:
        return iter(())

    def start(self, callback: KeyCallback | None = None) -> None:
        self.callback = callback

    def stop(self) -> None:
        pass


class FakeButton(PushButtonIf):
    callback: PushButtonCallbackIf | None = None

    def get_state(self) -> PushButtonState:
        return PushButtonState.RELEASED

    def set_callback(self, callback: PushButtonCallbackIf | None) -> None:
        self.callback = callback

    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass


class InputAdapterTest(unittest.TestCase):
    def test_keyboard_adapter_is_typed_against_reader_contract(self) -> None:
        self.assertTrue(
            {"open", "close", "read_keys", "start", "stop"} <= KeyboardReaderIf.__abstractmethods__
        )

    def test_keyboard_publishes_generic_button_press(self) -> None:
        handler = RecordingHandler()
        keyboard = FakeKeyboard()
        adapter = KeyboardInputAdapter(keyboard, InputDeviceId(InputDeviceType.KEYBOARD), handler)
        adapter.connect()
        assert keyboard.callback is not None
        keyboard.callback("KEY_HOME")

        self.assertEqual(handler.events[0].event_type, InputEventType.BUTTON_PRESSED)
        self.assertEqual(handler.events[0].value, "KEY_HOME")

    def test_pushbutton_publishes_press_and_release(self) -> None:
        handler = RecordingHandler()
        button = FakeButton()
        adapter = PushButtonInputAdapter(
            button, InputDeviceId(InputDeviceType.PUSHBUTTON, 2), handler
        )
        adapter.connect()
        assert button.callback is not None
        button.callback.pressed()
        button.callback.released()

        self.assertEqual(
            [event.event_type for event in handler.events],
            [InputEventType.BUTTON_PRESSED, InputEventType.BUTTON_RELEASED],
        )


if __name__ == "__main__":
    unittest.main()
