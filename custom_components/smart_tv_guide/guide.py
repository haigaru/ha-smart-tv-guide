"""Chương trình, chương trình yêu thích và câu nhắc. Không phụ thuộc Home Assistant."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, time
from typing import Any


def _fold(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def _letters(text: str) -> str:
    return re.sub(r"\W+", "", _fold(text))


@dataclass(frozen=True)
class Programme:
    channel: str
    title: str
    description: str
    start: datetime
    stop: datetime
    thumbnail: str | None = None

    @property
    def name(self) -> str:
        """Bỏ phần mô tả khi nó chỉ nhắc lại tiêu đề, vd. "Thời sự: Thời sự 19h 31/12/2026"."""
        if not self.description or _fold(self.description).startswith(_fold(self.title)):
            return self.description or self.title
        return f"{self.title}: {self.description}"

    @property
    def spoken(self) -> str:
        """Tên để loa đọc: bỏ giờ trong ngoặc, ngày tháng và tổng số tập."""
        title = re.sub(r"\s*\([^)]*\)", "", self.title).strip()
        if not self.description or _fold(self.description).startswith(_fold(title)):
            return title
        return f"{title}, {re.sub(r'([Tt]ập\s*\d+)\s*/\s*\d+', r'\1', self.description)}"

    @property
    def series(self) -> str | None:
        """Tên phim nhiều tập nằm trong mô tả, vd. "Tình khúc bản Gió - Tập 7/24"."""
        if not (found := re.match(r"(.+?)[\s\-.,_]*\btập\s*\d", self.description, re.IGNORECASE)):
            return None
        name = found[1]
        return None if _letters(name) == _letters(self.title) else name


def parse_programmes(channel: str, rows: Iterable[dict[str, Any]]) -> list[Programme]:
    """Đọc dữ liệu API; bỏ dòng hỏng và dòng trùng giờ bắt đầu."""
    found: dict[datetime, Programme] = {}
    for row in rows:
        try:
            start = datetime.fromisoformat(row["start"])
            stop = datetime.fromisoformat(row["stop"])
            title = " ".join(row["title"].split())
            description = " ".join((row.get("description") or "").split())
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        if title and start.tzinfo and stop.tzinfo and start < stop:
            found[start] = Programme(
                channel, title, description, start, stop, row.get("thumbnail")
            )
    return [found[start] for start in sorted(found)]


@dataclass(frozen=True)
class Favorite:
    keywords: tuple[str, ...]
    exclude: tuple[str, ...] = ()
    channels: tuple[str, ...] = ()  # trống = mọi kênh
    after: time = time(0)
    before: time = time(0)  # bằng `after` = cả ngày
    actions: tuple[str, ...] = ()

    def matches(self, programme: Programme) -> bool:
        if self.channels and programme.channel not in self.channels:
            return False
        at = programme.start.time()
        if self.after < self.before:
            if not self.after <= at < self.before:
                return False
        elif self.after > self.before and self.before <= at < self.after:
            return False  # khung giờ qua nửa đêm, vd. 22:00 tới 01:00
        text = _fold(f"{programme.title}: {programme.description}")
        return any(_fold(word) in text for word in self.keywords) and not any(
            _fold(word) in text for word in self.exclude
        )


def choices(programmes: Iterable[Programme], names: dict[str, str]) -> dict[str, str]:
    """{tên: nhãn} để chọn: phim nhiều tập trước, rồi tên chương trình; gộp chữ hoa, chữ thường."""
    films: dict[str, tuple[str, dict[str, set[str]]]] = {}
    titles: dict[str, tuple[str, dict[str, set[str]]]] = {}
    for programme in programmes:
        channel = names.get(programme.channel, programme.channel)
        film = programme.series if "phim" in _fold(programme.title) else None
        for group, name in ((films, film), (titles, programme.title)):
            if name:
                _, where = group.setdefault(_fold(name), (name, {}))
                where.setdefault(channel, set()).add(f"{programme.start:%H:%M}")
    result: dict[str, str] = {}
    for key in sorted(films):
        name, where = films[key]
        shown = "; ".join(f"{c} {', '.join(sorted(times)[-3:])}" for c, times in where.items())
        result[name] = f"{name} ({shown})"
    for key in sorted(titles):
        name, where = titles[key]
        if key not in films:
            result[name] = f"{name} ({', '.join(where)})"
    return result
