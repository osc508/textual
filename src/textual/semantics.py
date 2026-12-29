"""
Describes an app to assistive technology, such as screen readers.

In a terminal that supports [OSC 508](https://github.com/osc508/spec), Textual sends a
tree of what is on screen along with each frame. Widgets describe themselves with
[`Widget.get_semantics`][textual.widget.Widget.get_semantics], and carry out what a
screen reader asks of them in
[`Widget.perform_semantic_action`][textual.widget.Widget.perform_semantic_action].
"""

from __future__ import annotations

from osc508 import Action, ActionName, CustomAction, Element, Priority, Role, Selection

__all__ = [
    "Action",
    "ActionName",
    "CustomAction",
    "Element",
    "Priority",
    "Role",
    "Selection",
]
