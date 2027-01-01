"""Builds the tree that describes the screen to assistive technology."""

from __future__ import annotations

from typing import TYPE_CHECKING, Iterable, cast

import rich.repr
from osc508 import Action, Bounds, Element
from osc508 import Region as InlineRegion
from osc508 import Tree, one_line

from textual import events
from textual.content import Content
from textual.dom import DOMNode
from textual.geometry import Region
from textual.message import Message
from textual.visual import Visual, visualize

if TYPE_CHECKING:
    from textual.app import App
    from textual.screen import Screen
    from textual.widget import Widget

MAX_TEXT_LINES = 3
"""Text with more lines than this is described a line at a time."""

MAX_TEXT = 500
"""So is text with more characters than this."""

_NAMED_ROLES = frozenset(
    {
        "button",
        "checkbox",
        "combobox",
        "grid",
        "group",
        "link",
        "listbox",
        "log",
        "progressbar",
        "radio",
        "radiogroup",
        "searchbox",
        "switch",
        "tablist",
        "textbox",
        "tree",
    }
)
"""Roles that need a label, so one is looked for on screen if the widget has none."""

_DISABLED_ROLES = frozenset(
    {
        "button",
        "checkbox",
        "columnheader",
        "combobox",
        "grid",
        "gridcell",
        "group",
        "link",
        "listbox",
        "menu",
        "menubar",
        "menuitem",
        "menuitemcheckbox",
        "menuitemradio",
        "option",
        "radio",
        "radiogroup",
        "row",
        "rowheader",
        "scrollbar",
        "searchbox",
        "slider",
        "spinbutton",
        "switch",
        "tab",
        "tablist",
        "textbox",
        "toolbar",
        "tree",
        "treeitem",
    }
)
"""Roles that can be disabled. It means nothing on others, such as text."""

_REQUIRED_ROLES = frozenset(
    {
        "checkbox",
        "combobox",
        "listbox",
        "radiogroup",
        "searchbox",
        "spinbutton",
        "switch",
        "textbox",
        "tree",
    }
)
"""Roles that can be required."""


@rich.repr.auto
class SemanticsWanted(Message, bubble=False, verbose=True):
    """The terminal wants the whole tree."""


@rich.repr.auto
class SemanticsAction(Message, bubble=False):
    """Assistive technology acted on part of the tree."""

    def __init__(self, action: Action) -> None:
        self.action = action
        super().__init__()

    def __rich_repr__(self) -> rich.repr.Result:
        yield self.action


def has_words(text: str) -> bool:
    """Check that text says something, and isn't only lines, blocks or other decoration."""
    return any(character.isalnum() for character in text)


def join_lines(text: str, separator: str = " ") -> str:
    """Put text on one line, without the lines that are only decoration."""
    return separator.join(line.strip() for line in text.splitlines() if has_words(line))


def visual_text(widget: Widget, visual: Visual, width: int | None = None) -> str:
    """Get the text of a visual, without styles.

    Args:
        widget: The widget that shows the visual.
        visual: The visual.
        width: Width to render at, if it takes rendering to find the text.
    """
    if isinstance(visual, Content):
        return visual.plain.strip()
    strips = Visual.to_strips(
        widget, visual, width or widget.size.width or 80, None, widget.visual_style
    )
    return "\n".join(strip.text.rstrip() for strip in strips).strip()


def content_text(widget: Widget, content: object) -> str:
    """Get the text of anything a widget can show, without styles."""
    return visual_text(widget, visualize(widget, content))


def widget_text(widget: Widget) -> str:
    """Get the text a widget shows, or that the widgets in it do."""
    if children := widget.displayed_children:
        return " ".join(filter(None, map(widget_text, children)))
    if not renders_itself(widget):
        return ""
    text = visual_text(widget, widget._render())
    return one_line(text) if has_words(text) else ""


def renders_itself(widget: Widget) -> bool:
    """Check that a widget has something of its own to show."""
    from textual.widget import Widget

    return type(widget).render is not Widget.render


def handles_click(widget: Widget) -> bool:
    """Check if something happens when the widget is clicked, other than what does for every widget."""
    from textual.widget import Widget

    for cls in type(widget).__mro__:
        if cls is Widget:
            break
        if "on_click" in cls.__dict__ or "_on_click" in cls.__dict__:
            return True
        if events.Click in cls.__dict__.get("_decorated_handlers", {}):
            return True
    return False


def get_label(widget: Widget) -> str | None:
    """Find the name of a widget.

    That is the one it was given, or else its border's title, a label right before it, or
    its tooltip.
    """
    if widget.semantic_label:
        return widget.semantic_label
    if title := widget._border_title:
        if has_words(title.plain):
            return one_line(title.plain)
    if label := _get_preceding_label(widget):
        return label
    if widget.tooltip is not None:
        return content_text(widget, widget.tooltip) or None
    return None


def _get_preceding_label(widget: Widget) -> str | None:
    from textual.widgets import Label

    parent = widget.parent
    if parent is None or not widget.allow_focus():
        return None
    previous: Widget | None = None
    for sibling in cast("Widget", parent).displayed_children:
        if sibling is widget:
            break
        previous = sibling
    if isinstance(previous, Label):
        return widget_text(previous) or None
    return None


def _get_container_title(widget: Widget) -> str | None:
    """Get the title of the closest container that has one."""
    node = widget.parent
    while isinstance(node, DOMNode):
        title = getattr(node, "_border_title", None)
        if title is not None and has_words(title.plain):
            return one_line(title.plain)
        node = node.parent
    return None


class SemanticTreeBuilder:
    """Describes a screen, and finds the widget that an action is for."""

    def __init__(self, app: App) -> None:
        self._app = app
        self._targets: dict[str, tuple[Widget, str | None]] = {}
        """What each key in the last tree stands for: a widget, and maybe an item in it."""

    def get_target(self, key: str) -> tuple[Widget, str | None] | None:
        """Find what a key in the last tree stands for.

        Returns:
            A widget and the key it gave to an item in it, if it isn't the widget itself.
        """
        return self._targets.get(key)

    def build(self, screen: Screen) -> Tree:
        """Describe what is on screen."""
        self._targets = {}
        self._visible = screen._compositor.visible_widgets
        self._elements: dict[Widget, Element] = {}
        self._popups: list[tuple[Widget, Element, Widget]] = []
        self._popup_focus: dict[Widget, str | None] = {}
        focused = screen.focused
        if focused is None and not self._app.app_focus:
            # The terminal has lost the focus, and the widget gets it back with it.
            focused = self._app._last_focused_on_app_blur
            if focused is not None and (
                not focused.is_attached or focused.screen is not screen
            ):
                focused = None

        # Widgets with something to show, and what they are in.
        self._included: set[Widget] = {screen}
        for widget in [*self._visible, *([focused] if focused else [])]:
            node: Widget | None = widget
            while node is not None and node not in self._included:
                self._included.add(node)
                node = cast("Widget | None", node.parent)

        self._focused = focused
        children = self._describe(screen)
        for widget, element, popup in self._popups:
            self._popup_focus[widget] = self._connect_popup(widget, element, popup)
        root = Element(
            "group", key="app", label=self._app.title or None, children=children
        )

        focus: str | None = None
        ancestor: Widget | None = focused or screen
        while ancestor is not None and ancestor is not self._app:
            if ancestor in self._elements:
                element = self._elements[ancestor]
                focus = self._popup_focus.get(ancestor) or element.key
                if element.role == "radiogroup" and element.active_descendant:
                    # Screen readers say more about a radio button that has the focus itself.
                    focus = element.active_descendant
                    element.active_descendant = None
                break
            ancestor = cast("Widget | None", ancestor.parent)

        region = None
        if self._app.is_inline:
            region = InlineRegion(
                max(1, screen.outer_size.height), self._app._previous_cursor_position.y
            )
        return Tree(root=root, focus=focus, region=region)

    def _describe(self, widget: Widget) -> list[Element]:
        """Describe a widget and what is in it."""
        if widget not in self._included:
            return []
        placed = self._visible.get(widget)
        shown = widget.visible and (placed is not None or widget is self._focused)
        element = widget.get_semantics() if shown else None

        if element is not None:
            key = widget.semantic_key
            if key in self._targets:
                key = f"{key}\0{widget.sort_order}"
            self._elements[widget] = element
            self._targets[key] = (widget, None)
            self._place(widget, element, key)

        children: list[Element] = []
        for child in widget.semantic_children:
            children.extend(self._describe(child))
        if element is None:
            return children
        element.children = [*element.children, *children]

        if element.label is None and element.role in _NAMED_ROLES:
            element.label = get_label(widget)
            if element.label is None and element.placeholder:
                element.label = element.placeholder
                element.placeholder = None
        if element.role == "tablist" and element.label is None:
            element.label = _get_container_title(widget) or "Tabs"
        if element.role == "group" and "scroll_down" in element.actions:
            element.label = element.label or "Scrollable area"
            if element.description is None and widget.max_scroll_y > 0:
                # The focus stays here, so this is how scrolling with the keys is heard. It's
                # where an animation ends, or else every step on the way would be read out.
                top = round(widget.scroll_target_y)
                height = widget.scrollable_content_region.height
                total = widget.virtual_size.height
                element.description = (
                    f"lines {top + 1} to {min(top + height, total)} of {total}"
                )
        if element.role in ("dialog", "alertdialog") and element.label is None:
            element.label = _first_label(element.children)
        if element.description is None and element.role in _NAMED_ROLES:
            self._add_description(widget, element)
        self._merge_same_name(element)
        element.busy = element.busy or widget.loading
        if widget.semantic_required and element.role in _REQUIRED_ROLES:
            element.required = True
        if element.disabled or widget.is_disabled:
            element.disabled = element.role in _DISABLED_ROLES
            element.actions = ()

        popup = widget.semantic_popup
        if popup is not None:
            self._popups.append((widget, element, popup))
        return [element, *self._describe_scrollbars(widget, element)]

    def _describe_scrollbars(self, widget: Widget, element: Element) -> list[Element]:
        """Describe the scroll bars next to what they scroll, as a list only has options in it."""
        scrollbars: list[Element] = []
        for scrollbar, shown in (
            (widget._vertical_scrollbar, widget.show_vertical_scrollbar),
            (widget._horizontal_scrollbar, widget.show_horizontal_scrollbar),
        ):
            if scrollbar is None or not shown or element.key is None:
                continue
            for described in self._describe(scrollbar):
                described.label = element.label
                described.controls = (element.key,)
                if widget.is_disabled:
                    described.disabled = True
                    described.actions = ()
                scrollbars.append(described)
        return scrollbars

    def _merge_same_name(self, element: Element) -> None:
        """Leave out groups with the same name as what they are in, so it isn't read twice.

        A dialog often has a container in it with the dialog's title on its border.
        """
        if element.role not in ("group", "dialog", "alertdialog") or not element.label:
            return
        children: list[Element] = []
        for child in element.children:
            widget, item = self._targets.get(child.key or "", (None, None))
            if (
                child.role == "group"
                and child.label == element.label
                and not child.actions
                and widget is not None
                and item is None
                and widget is not self._focused
            ):
                element.description = element.description or child.description
                del self._elements[widget]
                children.extend(child.children)
            else:
                children.append(child)
        element.children = children

    def _place(self, widget: Widget, element: Element, key: str) -> None:
        """Set the keys and bounds of a widget's element, and of the items in it."""
        element.key = key
        placed = self._visible.get(widget)
        content = area = Region()
        if placed is not None:
            region, clip = placed
            area = region.intersection(clip)
            content = region.shrink(widget.gutter)
            if area:
                element.bounds = Bounds(*area)
        keys: dict[str, str] = {}

        def place_items(items: Iterable[Element]) -> None:
            for item in items:
                if item.key is not None:
                    keys[item.key] = f"{key}\0{item.key}"
                    self._targets[keys[item.key]] = (widget, item.key)
                    item.key = keys[item.key]
                if item.bounds is not None:
                    bounds = Region(*item.bounds).translate(content.offset)
                    bounds = bounds.intersection(content).intersection(area)
                    item.bounds = Bounds(*bounds) if bounds else None
                if widget.is_disabled:
                    item.disabled = item.role in _DISABLED_ROLES
                    item.actions = ()
                place_items(item.children)

        place_items(element.children)
        if element.active_descendant is not None:
            element.active_descendant = keys.get(
                element.active_descendant, element.active_descendant
            )

    def _add_description(self, widget: Widget, element: Element) -> None:
        """Describe a widget with its border's subtitle or its tooltip."""
        subtitle = widget._border_subtitle
        if subtitle is not None and has_words(subtitle.plain):
            element.description = subtitle.plain.strip()
        elif widget.tooltip is not None:
            tooltip = content_text(widget, widget.tooltip)
            if tooltip and tooltip != element.label:
                element.description = tooltip

    def _connect_popup(
        self, widget: Widget, element: Element, popup: Widget
    ) -> str | None:
        """Point a field at the list that the keys move through while it has the focus.

        Returns:
            The key of what has the focus, as far as assistive technology is concerned.
        """
        element.role = "combobox"
        described = self._elements.get(popup)
        return element.connect_list(
            described,
            None if described is None else described.active_descendant,
            at_item=widget.semantic_popup_entered,
        )


def _first_label(elements: Iterable[Element]) -> str | None:
    """Find the first text there is, to name a dialog by."""
    for element in elements:
        if element.label:
            return element.label
        if label := _first_label(element.children):
            return label
    return None
