"""Keys for the items of a list that have none of their own."""

from __future__ import annotations

from typing import Callable, Generic, Hashable, TypeVar

ItemType = TypeVar("ItemType", bound=Hashable)


class SemanticKeys(Generic[ItemType]):
    """Names items after what they say, so that a key never moves on to another item.

    A screen reader takes an item with the same key for the same item, and may not say
    anything when only its name is different. That rules out the place in the list as a
    key. The text works when a list is filled again with new objects too: what is still
    there keeps its key, so it isn't read again.

    An item keeps the key it first got, also if its text changes.
    """

    def __init__(self) -> None:
        self._keys: dict[ItemType, str] = {}
        self._items: dict[str, ItemType] = {}

    def get(self, item: ItemType, get_text: Callable[[], str]) -> str:
        """Get the key of an item.

        Args:
            item: The item.
            get_text: Gets what the item says. Only called the first time.
        """
        if item in self._keys:
            return self._keys[item]
        text = get_text()
        count = 1
        while (key := f"={text}\0{count}") in self._items:
            count += 1
        self._keys[item] = key
        self._items[key] = item
        return key

    def find(self, key: str) -> ItemType | None:
        """Get the item that has a key, if it is still there."""
        return self._items.get(key)

    def remove(self, item: ItemType) -> None:
        """Forget an item that was taken out of the list."""
        key = self._keys.pop(item, None)
        if key is not None:
            del self._items[key]

    def clear(self) -> None:
        """Forget all items."""
        self._keys.clear()
        self._items.clear()
