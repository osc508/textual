"""Provides a radio button widget."""

from __future__ import annotations

from osc508 import Action as SemanticAction
from osc508 import Element

from textual.widgets._toggle_button import ToggleButton


class RadioButton(ToggleButton):
    """A radio button widget that represents a boolean value.

    Note:
        A `RadioButton` is best used within a [RadioSet][textual.widgets.RadioSet].
    """

    BUTTON_INNER = "\u25cf"
    """The character used for the inside of the button."""

    class Changed(ToggleButton.Changed):
        """Posted when the value of the radio button changes.

        This message can be handled using an `on_radio_button_changed` method.
        """

        @property
        def radio_button(self) -> RadioButton:
            """The radio button that was changed."""
            assert isinstance(self._toggle_button, RadioButton)
            return self._toggle_button

        @property
        def control(self) -> RadioButton:
            """Alias for [Changed.radio_button][textual.widgets.RadioButton.Changed.radio_button]."""
            return self.radio_button

    def get_semantics(self) -> Element | None:
        from textual.widgets._radio_set import RadioSet

        element = super().get_semantics()
        if element is not None:
            element.role = "radio"
            if isinstance(self.parent, RadioSet):
                buttons = [
                    child
                    for child in self.parent.displayed_children
                    if isinstance(child, RadioButton)
                ]
                if self in buttons:
                    element.pos = buttons.index(self) + 1
                    element.size = len(buttons)
                element.actions = ("click", "focus")
        return element

    def perform_semantic_action(self, action: SemanticAction, item: str | None) -> None:
        from textual.widgets._radio_set import RadioSet

        if action.name == "focus" and isinstance(self.parent, RadioSet):
            # Like the arrow keys, this doesn't turn the button on.
            self.parent._selected = self.parent._nodes.index(self)
            self.parent.focus()
        else:
            super().perform_semantic_action(action, item)
