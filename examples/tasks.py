"""
A task list that a screen reader can use, in a terminal that supports OSC 508.

Textual describes its own widgets. This shows what is left for an app to do: name what has
no name on screen, and announce what doesn't show.
"""

from textual import on
from textual.app import App, ComposeResult
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Button, Checkbox, Footer, Input, Static


class TasksApp(App[None]):
    """Add tasks, tick them off, and archive them."""

    TITLE = "Tasks"
    BINDINGS = [
        ("ctrl+r", "archive", "Archive finished tasks"),
        ("escape", "quit", "Quit"),
    ]
    CSS = """
    #tasks { border: round $primary; height: 1fr; }
    #tasks:inline { height: auto; }
    #status { padding: 0 1; }
    Horizontal { height: auto; }
    """

    def compose(self) -> ComposeResult:
        field = Input(placeholder="What needs doing?")
        field.semantic_label = "New task"
        yield field
        with VerticalScroll(id="tasks", can_focus=False) as tasks:
            tasks.border_title = "To do"
            yield Checkbox("Water the plants")
            yield Checkbox("Call the library")
        with Horizontal():
            yield Button("Archive finished tasks")
        yield Static(id="status")
        yield Footer()

    def on_mount(self) -> None:
        self.count_tasks()

    @on(Checkbox.Changed)
    def count_tasks(self) -> None:
        tasks = self.query(Checkbox)
        finished = sum(task.value for task in tasks)
        self.query_one("#status", Static).update(f"{finished} of {len(tasks)} finished")

    @on(Input.Submitted)
    async def add_task(self, event: Input.Submitted) -> None:
        if event.value.strip():
            await self.query_one("#tasks").mount(Checkbox(event.value.strip()))
            event.input.clear()
            self.count_tasks()

    @on(Button.Pressed)
    async def action_archive(self) -> None:
        finished = [task for task in self.query(Checkbox) if task.value]
        for task in finished:
            await task.remove()
        self.count_tasks()
        self.announce(f"Archived {len(finished)}")


if __name__ == "__main__":
    app = TasksApp()
    app.run()
