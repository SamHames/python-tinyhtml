# (c) 2020 Niklas Fiekas <niklas.fiekas@backscattering.de>
#
# Licensed under the Apache License, Version 2.0 <LICENSE-APACHE or
# https://www.apache.org/licenses/LICENSE-2.0> or the MIT license <LICENSE-MIT
# or https://opensource.org/licenses/MIT>, at your option. This file may not be
# copied, modified, or distributed except according to those terms.

"""A tiny library to safely render compact HTML5 from Python expressions."""

from __future__ import annotations

__version__ = "1.3.0"  # Remember to update setup.py
__author__ = "Niklas Fiekas"
__all__ = [
    "Frag", "SupportsRender", "Attribute",
    "generate", "render",
    "h", "raw", "frag", "html",
]

import abc
from html import escape
from typing import Union, Dict, Iterable, Tuple, Protocol, runtime_checkable


class Frag(abc.ABC):
    @abc.abstractmethod
    def generate(self) -> Iterable[str]:
        ...

    def render(self) -> str:
        return render(self)

    _repr_html_ = __str__ = __html__ = render

    def __repr__(self) -> str:
        return f"raw({self.render()!r})"


@runtime_checkable
class SupportsDunderHTML(Protocol):
    def __html__(self) -> str:
        pass


@runtime_checkable
class SupportsJupyterReprHTML(Protocol):
    def _repr_html_(self) -> str:
        pass


RenderableItem = Union[SupportsDunderHTML, SupportsJupyterReprHTML, str, int, Frag, None]
SupportsRender = Union[RenderableItem, Iterable[RenderableItem]]


def generate(frag: SupportsRender) -> Iterable[str]:
    if frag is None:
        pass
    elif isinstance(frag, str):
        yield escape(frag, quote=False)
    elif isinstance(frag, Frag):
        yield from frag.generate()
    elif isinstance(frag, SupportsDunderHTML):
        yield frag.__html__()
    elif isinstance(frag, SupportsJupyterReprHTML):
        yield frag._repr_html_()
    elif isinstance(frag, bytes):
        raise TypeError(f"cannot render bytes as html: {frag!r}")
    elif hasattr(frag, "__iter__"):
        for c in frag:
            yield from generate(c)
    else:
        yield escape(str(frag), quote=False)


def render(frag: SupportsRender) -> str:

    return "".join(generate(frag))


Attribute = Union[str, int, bool, Iterable[Union[str, int, None]], Dict[str, bool], None]


class h(Frag):
    def __init__(self, __name: str, **attrs: Attribute) -> None:
        # See "Tag name" in
        # https://www.w3.org/TR/html52/syntax.html#writing-html-documents-elements.
        if not (__name and __name.isascii() and __name.isalnum()):
            raise ValueError(f"invalid html tag: {__name!r}")
        self.name = __name

        self.attrs = {_normalize_attr(attr): value for attr, value in attrs.items()}

    def generate(self) -> Iterable[str]:
        yield "<"
        yield self.name

        for attr, value in self.attrs.items():
            if value is False or value is None:
                # Falsy boolean attributes are omitted altogether:
                # https://www.w3.org/TR/html52/infrastructure.html#sec-boolean-attributes
                continue
            elif value is True:
                # Use the empty string as the value for truthy boolean
                # attributes:
                # https://www.w3.org/TR/html52/infrastructure.html#sec-boolean-attributes
                value = ""
            elif isinstance(value, str):
                pass
            elif isinstance(value, bytes):
                raise TypeError(f"cannot render bytes as html attribute: {value!r}")
            elif hasattr(value, "__iter__"):
                if isinstance(value, dict):
                    value = " ".join(key for key, val in value.items() if val)
                else:
                    value = " ".join(str(val) for val in value if val is not None)
                if not value:
                    # Omit attributes with empty lists or dictionaries entirely.
                    continue
            else:
                value = str(value)

            # Attribute name is normalized/validated in constructor.
            yield " "
            yield attr

            # Attribute value syntax:
            # https://www.w3.org/TR/html52/syntax.html#elements-attributes
            if not value:
                # If the value is an empty string, use empty attribute syntax.
                continue
            else:
                # Double-quoted attribute value syntax. No need to escape
                # single quotes, as quote=True would do:
                # https://github.com/python/cpython/blob/v3.9.0/Lib/html/__init__.py#L12-L25
                yield '="'
                yield escape(value, quote=False).replace('"', "&quot;")
                yield '"'

        yield ">"

    def __call__(self, *children: SupportsRender) -> _h:
        return _h(self, children)


class _h(Frag):
    def __init__(self, tag: h, children: Tuple[SupportsRender, ...]) -> None:
        self.tag = tag
        self.children = children

    def generate(self) -> Iterable[str]:
        yield from self.tag.generate()
        for child in self.children:
            yield from generate(child)

        yield "</"
        yield self.tag.name
        yield ">"


class raw(Frag):
    def __init__(self, html: str) -> None:
        self.html = html

    def generate(self) -> Iterable[str]:
        yield self.html


class frag(Frag):
    def __init__(self, *children: SupportsRender):
        self.children = children

    def generate(self) -> Iterable[str]:
        for child in self.children:
            yield from generate(child)


class html(h):
    def __init__(self, **attrs: Attribute) -> None:
        super().__init__("html", **attrs)

    def generate(self) -> Iterable[str]:
        yield "<!DOCTYPE html>"
        yield from super().generate()


def _normalize_attr(attr: str) -> str:
    if attr == "klass":
        return "class"

    if "_" in attr:
        attr = attr.rstrip("_").replace("_", "-")

    # Slightly more restrictive than "Attribute names" in
    # https://www.w3.org/TR/html52/syntax.html#elements-attributes.
    if not (attr and attr.isascii() and all(ch.isalnum() or ch == "-" for ch in attr)):
        raise ValueError(f"invalid html attribute name: {attr!r}")

    return attr
