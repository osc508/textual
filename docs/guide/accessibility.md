# Accessibility

A screen reader can only read out the characters in a terminal. It can't tell that some of them are a button, which row of a list is highlighted, or where the border ends and the text begins.

In a terminal that supports [OSC 508](https://github.com/osc508/spec), Textual tells the terminal what is on screen, and the terminal passes that on to screen readers and other assistive technology. The user hears "Water the plants, checkbox, not checked" rather than "▐X▌ Water the plants". Nothing is sent to other terminals, or while nothing is reading the screen.

Textual describes its own widgets, so most of this works without changes to your app.

## Labels

A control needs a name, or else a screen reader can only say what kind of control it is. Textual uses the first of these that a widget has:

1. its [`semantic_label`][textual.widget.Widget.semantic_label]
2. the title of its border
3. the text of a [`Label`](../widgets/label.md) right before it
4. its tooltip
5. its placeholder

Set `semantic_label` if none of them says what the widget is for:

```python
field = Input(placeholder="What needs doing?")
field.semantic_label = "New task"
```

It also names containers and modal screens.

## Required fields

Set [`semantic_required`][textual.widget.Widget.semantic_required] on a field that can't be left empty, so that screen readers say so before the user gets an error:

```python
field.semantic_required = True
```

## Announcements

[Notifications](../widgets/toast.md) are read out when they show up. Use [`App.announce`][textual.app.App.announce] for something that a user who sees the screen would notice, but that has no text of its own:

```python
self.announce("Archived 3 tasks")
```

## Fields with suggestions

If keys that are typed into a field also move through a list, the field keeps the focus and the list doesn't. Set [`semantic_popup`][textual.widget.Widget.semantic_popup] on the field to the widget with the list, and screen readers will read out the highlighted option:

```python
field.semantic_popup = self.query_one(OptionList)
```

## Custom widgets

A widget that shows text is described as text, or as a button if it handles clicks. If yours is something else, override [`get_semantics`][textual.widget.Widget.get_semantics] to say what:

```python
from textual.reactive import reactive
from textual.semantics import Action, Element
from textual.widget import Widget


class Rating(Widget, can_focus=True):
    stars = reactive(3)

    def get_semantics(self) -> Element:
        return Element(
            "slider",
            label="Rating",
            num=self.stars,
            min=0,
            max=5,
            actions=("focus", "increment", "decrement"),
        )

    def perform_semantic_action(self, action: Action, item: str | None) -> None:
        if action.name == "increment":
            self.stars += 1
        elif action.name == "decrement":
            self.stars -= 1
        else:
            super().perform_semantic_action(action, item)
```

Roles are those of [ARIA](https://www.w3.org/TR/wai-aria/#role_definitions). List the actions that make sense for the widget, and carry them out in [`perform_semantic_action`][textual.widget.Widget.perform_semantic_action].

Items that aren't widgets of their own, such as the rows of a list, go in the element's `children`. Give each a `key` that stays the same for as long as the item does. `perform_semantic_action` gets that key as `item`.

## Turning it off

Set the environment variable `TEXTUAL_SEMANTICS` to `0`, and Textual won't ask the terminal.
