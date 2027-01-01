"""What Textual tells assistive technology about an app."""

from __future__ import annotations

import osc508
import pytest

from textual import events
from textual._semantic_tree import SemanticsAction
from textual._wait import wait_for_idle
from textual.app import App, ComposeResult
from textual.containers import Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.semantics import Action, Element, Selection
from textual.widget import Widget
from textual.widgets import (
    Button,
    Checkbox,
    Collapsible,
    DataTable,
    Footer,
    Input,
    Label,
    ListItem,
    ListView,
    Log,
    Markdown,
    OptionList,
    ProgressBar,
    RadioButton,
    RadioSet,
    Select,
    SelectionList,
    Static,
    Switch,
    TabbedContent,
    TabPane,
    TextArea,
    Tree,
)
from textual.widgets.option_list import Option


class SemanticApp(App[None]):
    """An app with the widgets it is given."""

    TITLE = "Test"

    def __init__(self, *content: Widget) -> None:
        super().__init__()
        self.content = content

    def compose(self) -> ComposeResult:
        yield from self.content

    @property
    def tree(self) -> osc508.Tree:
        return self._semantic_tree_builder.build(self.screen)

    @property
    def described(self) -> list[str]:
        """The tree without its root."""
        lines = osc508.format(self.tree).splitlines()
        assert lines[0].startswith('group "Test"')
        return [line[2:] for line in lines[1:]]

    def find(self, role: str, label: str | None = None) -> Element:
        def search(element: Element):
            if element.role == role and label in (None, element.label):
                yield element
            for child in element.children:
                yield from search(child)

        return next(search(self.tree.root))

    async def act(self, element: Element, name: str, **details) -> None:
        assert name in element.actions
        self.post_message(SemanticsAction(Action(element.key, name, **details)))
        for _ in range(3):
            # What happens can take a few messages.
            await wait_for_idle(0)
            await self.animator.wait_until_complete()


async def test_text_and_containers():
    """Containers only show up if they are named, and decoration never does."""
    group = Vertical(Static("inside"))
    group.border_title = "Details"
    app = SemanticApp(
        Vertical(Static("[b]Hello[/b]\n─────\nthere")), Static("═══ ▶"), group
    )
    async with app.run_test():
        assert app.described == [
            'text "Hello there"',
            'group "Details"',
            '  text "inside"',
        ]


async def test_only_what_is_on_screen():
    app = SemanticApp(VerticalScroll(*[Label(f"Row {n}") for n in range(100)]))
    async with app.run_test(size=(40, 5)) as pilot:
        app.query_one(VerticalScroll).scroll_to(y=50, animate=False)
        await pilot.pause()
        assert [line for line in app.described if "Row" in line] == [
            f'  text "Row {n}"' for n in range(50, 55)
        ]
        assert app.described[0].startswith('group "Scrollable area"')


async def test_long_text_is_described_by_line():
    app = SemanticApp(VerticalScroll(Static("\n".join(f"L{n}" for n in range(99)))))
    async with app.run_test(size=(40, 3)) as pilot:
        app.query_one(VerticalScroll).scroll_to(y=10, animate=False)
        await pilot.pause()
        lines = [element for element in app.find("generic").children]
        assert [line.label for line in lines] == ["L10", "L11", "L12"]
        assert lines[1].bounds[1] == 1


async def test_labels():
    """A label comes from the widget, its border, the label before it, or its placeholder."""
    named = Input()
    named.semantic_label = "Named"
    titled = Input()
    titled.border_title = "Titled"
    app = SemanticApp(
        named,
        titled,
        Label("Before"),
        Input(placeholder="Hint"),
        Input(placeholder="Only a hint"),
        Input(tooltip="Tip"),
        Switch(),
    )
    async with app.run_test(size=(80, 40)):
        assert [
            (element.label, element.placeholder, element.description)
            for element in app.tree.root.children
            if element.role == "textbox"
        ] == [
            ("Named", None, None),
            ("Titled", None, None),
            ("Before", "Hint", None),
            ("Only a hint", None, None),
            ("Tip", None, None),
        ]


async def test_controls():
    app = SemanticApp(
        Button("Go"),
        Button("Stop", disabled=True),
        Checkbox("Agree", True),
        RadioSet(RadioButton("One"), RadioButton("Two", value=True)),
        Collapsible(Label("hidden"), title="More"),
        ProgressBar(total=4),
    )
    async with app.run_test(size=(80, 40)) as pilot:
        app.query_one(ProgressBar).advance(1)
        await pilot.pause()
        assert app.described == [
            'button "Go" [click, focus] *',
            'button "Stop" disabled',
            'checkbox "Agree" checked=true [click, focus]',
            "radiogroup [focus]",
            '  radio "One" checked=false 1/2 [click, focus]',
            '  radio "Two" checked=true 2/2 [click, focus]',
            'button "More" collapsed [click, focus, expand]',
            'progressbar value="25%" num=1',
        ]
        progress = app.find("progressbar")
        assert (progress.num, progress.min, progress.max) == (1, 0, 4)
        assert app.find("button", "Go").bounds == (0, 0, 16, 3)

        await app.act(app.find("checkbox"), "click")
        await app.act(app.find("button", "More"), "expand")
        await app.act(app.find("radio", "One"), "click")
        await pilot.pause()
        assert app.find("checkbox").checked is False
        assert app.find("text", "hidden")
        assert app.find("radio", "One").checked is True


async def test_radio_buttons_have_the_focus_themselves():
    app = SemanticApp(RadioSet(RadioButton("One"), RadioButton("Two", value=True)))
    async with app.run_test() as pilot:
        assert app.tree.focus == app.find("radio", "One").key
        await pilot.press("down", "up")
        assert app.tree.focus == app.find("radio", "One").key
        # That only moves there, and so does this.
        assert app.find("radio", "Two").checked is True
        await app.act(app.find("radio", "Two"), "focus")
        assert app.tree.focus == app.find("radio", "Two").key
        await app.act(app.find("radio", "One"), "focus")
        assert app.tree.focus == app.find("radio", "One").key
        assert app.find("radio", "One").checked is False


async def test_only_what_can_be_disabled_is():
    app = SemanticApp(Vertical(Label("Text"), Button("Go"), disabled=True))
    async with app.run_test():
        assert app.described == ['text "Text"', 'button "Go" disabled']


async def test_input():
    class InputApp(SemanticApp):
        def compose(self) -> ComposeResult:
            yield Input("Ada")
            yield Input("hunter2", password=True)

    app = InputApp()
    async with app.run_test() as pilot:
        field = app.find("textbox")
        assert (field.value, field.selection) == ("Ada", (0, 3))
        await app.act(field, "set_value", value="Grace")
        await app.act(field, "set_selection", selection=Selection(1, 2))
        await pilot.pause()
        field = app.find("textbox")
        assert (field.value, field.selection) == ("Grace", (1, 2))
        assert "hunter2" not in osc508.format(app.tree)


async def test_text_area_describes_the_lines_on_screen():
    area = TextArea("\n".join(f"line {n}" for n in range(50)))
    app = SemanticApp(area)
    async with app.run_test(size=(40, 6)) as pilot:
        area.move_cursor((20, 3))
        await pilot.pause()
        field = app.find("textbox")
        lines = field.value.splitlines()
        assert len(lines) == 4
        first = int(lines[0][5:])
        assert field.description == f"Lines {first + 1} to {first + 4} of 50"
        # The caret is where it is in the document.
        before = field.value[: field.selection.focus]
        assert before.splitlines()[-1] == "lin"
        assert "line 20" in lines

        await app.act(field, "set_selection", selection=Selection(7, 7))
        await pilot.pause()
        assert area.cursor_location[0] in (first, first + 1)
        await app.act(app.find("textbox"), "set_value", value="new")
        await pilot.pause()
        assert area.text.splitlines()[:first] == [f"line {n}" for n in range(first)]
        assert "new" in area.text.splitlines()
        assert area.document.line_count == 47


async def test_option_list():
    options = OptionList(
        "One",
        None,
        Option("Two", id="two"),
        Option("Three", disabled=True),
        *"abcdefgh",
    )
    app = SemanticApp(options)
    async with app.run_test(size=(40, 7)) as pilot:
        await pilot.press("down")
        await pilot.press("down")
        listbox = app.find("listbox")
        assert app.tree.focus == listbox.key
        assert [item.label for item in listbox.children] == ["One", "Two", "Three", "a"]
        assert [item.pos for item in listbox.children] == [1, 2, 3, 4]
        assert listbox.children[0].size == 11
        # The line between the first two is no part of either.
        assert [item.bounds[1] for item in listbox.children] == [1, 3, 4, 5]
        active = {item.key: item for item in listbox.children}[
            listbox.active_descendant
        ]
        assert options.highlighted == 3
        assert active.label == "a" and active.selected
        await app.act(app.find("option", "One"), "focus")
        await pilot.pause()
        assert options.highlighted == 0


async def test_option_keys_follow_the_options():
    def key(label: str) -> str:
        return app.find("option", label).key

    options = OptionList("Apple", "Apricot", "Same", "Same")
    app = SemanticApp(options)
    async with app.run_test() as pilot:
        apple, apricot = key("Apple"), key("Apricot")
        same = [item.key for item in app.find("listbox").children[2:]]
        assert len({apple, apricot, *same}) == 4

        # Another option in the same place, as when a list is filtered.
        options.set_options(["Apricot"])
        await pilot.pause()
        assert key("Apricot") == apricot

        # The same option again, in another place.
        options.set_options(["Avocado", "Apple"])
        await pilot.pause()
        assert key("Avocado") not in (apple, apricot)
        assert key("Apple") == apple

        # An option that changes is still the same one.
        options.replace_option_prompt_at_index(1, "Apple pie")
        await pilot.pause()
        assert key("Apple pie") == apple
        await app.act(app.find("option", "Apple pie"), "focus")
        await pilot.pause()
        assert options.highlighted == 1


async def test_selection_list():
    app = SemanticApp(SelectionList(("a", 0), ("b", 1, True)))
    async with app.run_test() as pilot:
        listbox = app.find("listbox")
        assert listbox.multiselectable
        assert [item.selected for item in listbox.children] == [False, True]
        await app.act(app.find("option", "a"), "click")
        await pilot.pause()
        assert app.query_one(SelectionList).selected == [1, 0]


async def test_select():
    select: Select[int] = Select([("Red", 1), ("Green", 2)], prompt="Pick", value=2)
    app = SemanticApp(Label("Colour"), select)
    async with app.run_test() as pilot:
        assert app.described[1:] == [
            'combobox "Colour" value="Green" collapsed readonly [click, focus, expand] *'
        ]
        await app.act(app.find("combobox"), "expand")
        await pilot.pause()
        listbox = app.find("listbox", "Colour")
        assert app.tree.focus == listbox.key
        assert app.find("combobox").expanded
        await app.act(app.find("option", "Red"), "click")
        await pilot.pause()
        assert select.value == 1
        assert app.tree.focus == app.find("combobox").key


async def test_list_view():
    app = SemanticApp(
        ListView(ListItem(Label("One"), Label("1")), ListItem(Label("Two")))
    )
    async with app.run_test() as pilot:
        assert app.described == [
            "listbox [focus] *",
            '  option "One 1" selected 1/2 [click]',
            '  option "Two" 2/2 [click]',
        ]
        await app.act(app.find("option", "Two"), "click")
        await pilot.pause()
        assert app.find("listbox").active_descendant == app.find("option", "Two").key


async def test_tree():
    tree: Tree[None] = Tree("Root")
    tree.root.expand()
    tree.root.add("Folder").add_leaf("File")
    tree.root.add_leaf("Other")
    app = SemanticApp(tree)
    async with app.run_test() as pilot:
        await pilot.press("down")
        assert app.described == [
            "tree [focus] *",
            '  treeitem "Root" expanded level=1 1/1 [click, focus, collapse]',
            '  treeitem "Folder" selected collapsed level=2 1/2 [click, focus, expand]',
            '  treeitem "Other" level=2 2/2 [click, focus]',
        ]
        assert app.find("tree").active_descendant == app.find("treeitem", "Folder").key
        await app.act(app.find("treeitem", "Folder"), "expand")
        await pilot.pause()
        assert app.find("treeitem", "File").level == 3


async def test_tree_keys_follow_the_nodes():
    tree: Tree[None] = Tree("Root")
    tree.root.expand()
    tree.root.add_leaf("One")
    app = SemanticApp(tree)
    async with app.run_test() as pilot:
        await pilot.press("down")
        one = app.find("treeitem", "One").key
        tree.clear()
        tree.root.add_leaf("Other")
        await pilot.pause()
        assert app.find("treeitem", "Other").key != one
        tree.clear()
        tree.root.add_leaf("Other")
        tree.root.add_leaf("One")
        await pilot.pause()
        assert app.find("treeitem", "One").key == one
        await app.act(app.find("treeitem", "One"), "focus")
        await pilot.pause()
        assert tree.cursor_line == 2


@pytest.mark.parametrize("cursor_type", ["cell", "row"])
async def test_data_table_keys_follow_the_rows(cursor_type):
    def active() -> str | None:
        return app.find("grid").active_descendant

    table: DataTable[str] = DataTable(cursor_type=cursor_type)
    app = SemanticApp(table)
    async with app.run_test() as pilot:
        table.add_column("Name", key="name")
        table.add_rows([["Pear"], ["Fig"], ["Kiwi"]])
        await pilot.pause()
        pear = active()
        table.remove_row(table.ordered_rows[0].key)
        await pilot.pause()
        fig = active()
        assert fig != pear
        table.sort("name", reverse=True)
        await pilot.pause()
        assert active() not in (pear, fig)
        table.move_cursor(row=1)
        await pilot.pause()
        assert active() == fig

        # The same rows again are still the same.
        table.clear()
        table.add_rows([["Kiwi"], ["Fig"]])
        table.move_cursor(row=1)
        await pilot.pause()
        assert active() == fig
        await app.act(app.find("gridcell", "Kiwi"), "focus")
        await pilot.pause()
        assert table.cursor_row == 0


@pytest.mark.parametrize("cursor_type", ["cell", "row"])
async def test_data_table(cursor_type):
    table: DataTable[str] = DataTable(cursor_type=cursor_type)
    app = SemanticApp(table)
    async with app.run_test(size=(40, 5)) as pilot:
        table.add_columns("Name", "Age")
        table.add_rows([[f"P{n}", str(n)] for n in range(30)])
        table.move_cursor(row=20, column=1)
        await pilot.pause()
        grid = app.find("grid")
        assert (grid.rows, grid.cols) == (30, 2)
        header, *rows = grid.children
        assert [cell.label for cell in header.children] == ["Name", "Age"]
        assert len(rows) <= 4
        assert 20 in [row.row for row in rows]
        if cursor_type == "cell":
            active = app.find("gridcell", "20")
            assert active.description == "Age"
        else:
            active = app.find("row", "P20, 20")
            assert active.pos == 21
        assert active.selected
        assert grid.active_descendant == active.key
        await app.act(app.find("gridcell", "P19"), "focus")
        await pilot.pause()
        assert table.cursor_row == 19


async def test_empty_data_table():
    app = SemanticApp(DataTable())
    async with app.run_test():
        assert app.described == ["grid [focus] *", "  row"]


async def test_tabs():
    app = SemanticApp(
        _tabs(TabPane("First", Label("one")), TabPane("Second", Label("two")))
    )
    async with app.run_test() as pilot:
        assert app.described == [
            'tablist "Tabs" [focus] *',
            '  tab "First" selected 1/2 [click]',
            '  tab "Second" 2/2 [click]',
            'tabpanel "First"',
            '  text "one"',
        ]
        await app.act(app.find("tab", "Second"), "click")
        await pilot.pause()
        assert app.find("tabpanel", "Second")
        assert app.find("tablist").active_descendant == app.find("tab", "Second").key


def _tabs(*panes: TabPane) -> TabbedContent:
    content = TabbedContent()
    for pane in panes:
        content.compose_add_child(pane)
    return content


async def test_markdown():
    app = SemanticApp(Markdown("# Title\n\nText\n\n- one\n\n```\nx = 1\n```\n"))
    async with app.run_test(size=(80, 40)):
        assert app.described == [
            'heading "Title" level=1',
            'text "Text"',
            "list",
            "  listitem",
            '    text "one"',
            'code value="x = 1"',
        ]


async def test_log():
    log = Log()
    app = SemanticApp(log)
    async with app.run_test(size=(40, 3)) as pilot:
        # The last line that is shown is the empty one that comes next.
        log.write_lines(["one", "two", "three", "four"])
        await pilot.pause()
        assert app.find("log").value == "three\nfour"


async def test_modal_screen_is_a_dialog():
    """Only the dialog can be used, so nothing else is described."""

    class Dialog(ModalScreen[None]):
        def compose(self) -> ComposeResult:
            yield Label("Delete it?")
            yield Button("Yes")

    app = SemanticApp(Button("Delete"))
    async with app.run_test() as pilot:
        await app.push_screen(Dialog())
        await pilot.pause()
        assert app.described == [
            'dialog "Delete it?"',
            '  text "Delete it?"',
            '  button "Yes" [click, focus] *',
        ]


async def test_command_palette_has_the_focus_where_the_user_is():
    app = SemanticApp()
    async with app.run_test() as pilot:
        await pilot.press("ctrl+p")
        await pilot.pause(0.5)
        field = app.find("combobox")
        assert app.tree.focus == field.key
        assert field.expanded
        assert field.controls == (app.find("listbox").key,)
        first = app.find("listbox").children[0].key
        assert field.active_descendant == first
        # Another command in the same place is another option.
        await pilot.press("q")
        await pilot.pause(0.5)
        assert app.find("combobox").active_descendant not in (None, first)
        # The arrow keys go to a command, and typing goes back to the field.
        await pilot.press("down")
        command = app.screen.query_one("CommandList").get_semantics()
        assert app.tree.focus.endswith(command.active_descendant)
        assert app.find("combobox").active_descendant is None
        await pilot.press("left")
        assert app.tree.focus == app.find("combobox").key
        await pilot.press("down", "u")
        assert app.tree.focus == app.find("combobox").key


async def test_notifications():
    app = SemanticApp()
    async with app.run_test(notifications=True) as pilot:
        app.notify("Saved", title="Done")
        app.notify("Broken", severity="error")
        await pilot.pause()
        assert app.find("status").label == "Done Saved"
        alert = app.find("alert")
        assert alert.label == "Broken"
        await app.act(alert, "dismiss")
        await pilot.pause()
        assert "Broken" not in osc508.format(app.tree)


async def test_same_name_is_not_repeated():
    """A dialog and the box in it with the dialog's title are one thing."""

    class Dialog(ModalScreen[None]):
        def compose(self) -> ComposeResult:
            box = Vertical(Static("Sure?"), Button("Yes"))
            box.border_title = "Delete"
            box.border_subtitle = "Can't be undone"
            yield box

    app = SemanticApp()
    async with app.run_test() as pilot:
        await app.push_screen(Dialog())
        await pilot.pause()
        assert app.described == [
            'dialog "Delete" (Can\'t be undone)',
            '  text "Sure?"',
            '  button "Yes" [click, focus] *',
        ]


async def test_focus_is_kept_while_the_terminal_has_none():
    app = SemanticApp(Button("One"), Button("Two"))
    async with app.run_test() as pilot:
        await pilot.press("tab")
        focus = app.tree.focus
        app.post_message(events.AppBlur())
        await pilot.pause()
        assert app.focused is None
        assert app.tree.focus == focus


async def test_footer_keys_stay_the_same():
    """The footer makes new widgets when the focus moves, but they are the same keys."""

    class FooterApp(SemanticApp):
        BINDINGS = [("ctrl+s", "save", "Save")]

    app = FooterApp(Button("One"), Button("Two"), Footer())
    async with app.run_test() as pilot:
        await pilot.pause()
        key = app.find("button", "Save")
        assert key.description == "ctrl+s"
        widget = app._semantic_tree_builder.get_target(key.key)
        await pilot.press("tab")
        await pilot.pause()
        assert app.find("button", "Save").key == key.key
        assert app._semantic_tree_builder.get_target(key.key) != widget


async def test_custom_widget():
    class Rating(Widget, can_focus=True):
        stars = 3

        def get_semantics(self) -> Element:
            return Element(
                "slider",
                label="Rating",
                num=self.stars,
                min=0,
                max=5,
                actions=("increment",),
            )

        def perform_semantic_action(self, action: Action, item: str | None) -> None:
            self.stars += 1

    app = SemanticApp(Rating())
    async with app.run_test() as pilot:
        await app.act(app.find("slider"), "increment")
        await pilot.pause()
        assert app.find("slider").num == 4


async def test_clickable_text_is_a_button():
    clicks = []

    class Clickable(Static):
        def on_click(self) -> None:
            clicks.append(self)

    app = SemanticApp(Clickable("Press me"))
    async with app.run_test() as pilot:
        await app.act(app.find("button", "Press me"), "click")
        await pilot.pause()
        assert len(clicks) == 1


async def test_scrollbars():
    """Scroll bars say how far down the user is, and are next to what they scroll."""
    lines = Static("\n".join("wide " * 30 for _ in range(50)))
    lines.styles.width = 150
    area = VerticalScroll(lines)
    area.semantic_label = "Notes"
    area.styles.overflow_x = "auto"
    app = SemanticApp(area)
    async with app.run_test(size=(40, 10)) as pilot:
        await pilot.pause()
        element = app.find("group", "Notes")
        vertical, horizontal = [
            child for child in app.tree.root.children if child.role == "scrollbar"
        ]
        assert (vertical.num, vertical.min, vertical.orientation) == (0, 0, None)
        assert vertical.max == area.max_scroll_y
        assert horizontal.orientation == "horizontal"
        assert horizontal.max == area.max_scroll_x
        for scrollbar in (vertical, horizontal):
            assert scrollbar.label == "Notes"
            assert list(scrollbar.controls) == [element.key]
        await app.act(vertical, "scroll_down")
        await pilot.wait_for_animation()
        assert area.scroll_y > 0
        assert app.find("scrollbar").num == round(area.scroll_y)
        total = area.virtual_size.height
        assert element.description == f"lines 1 to 9 of {total}"
        top, height = round(area.scroll_y), area.scrollable_content_region.height
        description = app.find("group", "Notes").description
        assert description == f"lines {top + 1} to {top + height} of {total}"


async def test_required():
    """Fields can say that they have to be filled in, and other widgets can't."""
    name = Input(placeholder="Name")
    name.semantic_required = True
    button = Button("Save")
    button.semantic_required = True
    async with SemanticApp(name, button).run_test() as pilot:
        assert pilot.app.find("textbox").required
        assert not pilot.app.find("button").required


async def test_select_names_its_list():
    """A select says which list it opens."""
    app = SemanticApp(Select([("Red", 1), ("Green", 2)], prompt="Pick"))
    async with app.run_test() as pilot:
        assert not app.find("combobox").controls
        await app.act(app.find("combobox"), "expand")
        await pilot.pause()
        assert list(app.find("combobox").controls) == [app.find("listbox").key]
