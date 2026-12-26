from collections.abc import Callable, Iterator
from typing import Any, SupportsIndex


class LazyString(object):
    def __init__(
        self, func: Callable[..., object], *args: object, **kwargs: object
    ) -> None:
        self._func = func
        self._args = args
        self._kwargs = kwargs

    def __getattr__(self, attr: str) -> Any:
        if attr == "__setstate__":
            raise AttributeError(attr)

        string = str(self)
        if hasattr(string, attr):
            return getattr(string, attr)

        raise AttributeError(attr)

    def __repr__(self) -> str:
        return "l'{0}'".format(str(self))

    def __str__(self) -> str:
        return str(self._func(*self._args, **self._kwargs))

    def __format__(self, format_spec: str) -> str:
        return format(str(self), format_spec)

    def __len__(self) -> int:
        return len(str(self))

    def __getitem__(self, key: SupportsIndex | slice) -> str:
        return str(self)[key]

    def __iter__(self) -> Iterator[str]:
        return iter(str(self))

    def __contains__(self, item: str) -> bool:
        return item in str(self)

    def __add__(self, other: "str | LazyString") -> str:
        return str(self) + other

    def __radd__(self, other: "str | LazyString") -> str:
        return other + str(self)

    def __mul__(self, other: SupportsIndex) -> str:
        return str(self) * other

    def __rmul__(self, other: SupportsIndex) -> str:
        return other * str(self)

    def __lt__(self, other: "str | LazyString") -> bool:
        return str(self) < other

    def __le__(self, other: "str | LazyString") -> bool:
        return str(self) <= other

    def __eq__(self, other: object) -> bool:
        return str(self) == other

    def __ne__(self, other: object) -> bool:
        return str(self) != other

    def __gt__(self, other: "str | LazyString") -> bool:
        return str(self) > other

    def __ge__(self, other: "str | LazyString") -> bool:
        return str(self) >= other

    def __html__(self) -> str:
        return str(self)

    def __hash__(self) -> int:
        return hash(str(self))

    def __mod__(self, other: object) -> str:
        return str(self) % other

    def __rmod__(self, other: str) -> str:
        return other % str(self)
