"""Chuyển kênh TV, đọc loa và báo điện thoại khi chương trình yêu thích bắt đầu."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from datetime import datetime, time, timedelta
from typing import Any

from homeassistant.components.media_player import ATTR_INPUT_SOURCE, ATTR_INPUT_SOURCE_LIST
from homeassistant.const import ATTR_ENTITY_ID, STATE_HOME, STATE_ON
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later, async_track_state_change_event

from .const import (
    ACTION_PHONE,
    ACTION_SPEAKER,
    ACTION_TV,
    CONF_ACTIONS,
    CONF_AFTER,
    CONF_BEFORE,
    CONF_CHANNELS,
    CONF_EXCLUDE,
    CONF_KEYWORDS,
    CONF_PEOPLE,
    CONF_PHONES,
    CONF_PRE_SOURCE,
    CONF_PRESENCE,
    CONF_SPEAKERS,
    CONF_TTS_ENGINE,
    CONF_TTS_SCRIPT,
    CONF_TV,
    CONF_WAIT,
    DOMAIN,
    SUBENTRY_FAVORITE,
)
from .coordinator import GuideConfigEntry, GuideCoordinator
from .guide import Favorite, Programme

_LOGGER = logging.getLogger(__name__)
OFF_STATES = ("off", "standby", "unavailable", "unknown")


def load_favorites(entry: GuideConfigEntry) -> list[Favorite]:
    return [
        Favorite(
            keywords=tuple(sub.data[CONF_KEYWORDS]),
            exclude=tuple(sub.data.get(CONF_EXCLUDE, ())),
            channels=tuple(sub.data.get(CONF_CHANNELS, ())),
            after=time.fromisoformat(sub.data[CONF_AFTER]),
            before=time.fromisoformat(sub.data[CONF_BEFORE]),
            actions=tuple(sub.data[CONF_ACTIONS]),
        )
        for sub in entry.subentries.values()
        if sub.subentry_type == SUBENTRY_FAVORITE
    ]


class Reminder:
    def __init__(
        self, hass: HomeAssistant, entry: GuideConfigEntry, coordinator: GuideCoordinator
    ) -> None:
        self.hass = hass
        self.entry = entry
        self.options = entry.options
        self.coordinator = coordinator
        self.favorites = load_favorites(entry)
        self._tuned: Programme | None = None  # chương trình gần nhất đã chuyển kênh tới
        self._task: asyncio.Task[None] | None = None
        self._stop_waiting: Callable[[], None] | None = None
        coordinator.on_start = self._started
        entry.async_on_unload(self._cancel_wait)

    @callback
    def _started(self, programmes: list[Programme]) -> None:
        if not self._any_state(CONF_PEOPLE, STATE_HOME):
            return
        wants: dict[Programme, set[str]] = {}
        # Duyệt theo thứ tự yêu thích: trùng giờ thì mục thêm trước được TV.
        for favorite in self.favorites:
            for programme in programmes:
                if favorite.matches(programme):
                    wants.setdefault(programme, set()).update(favorite.actions)
        for programme, actions in wants.items():
            self.entry.async_create_background_task(
                self.hass, self._announce(programme, actions), f"{DOMAIN} announce"
            )
        if self.options.get(CONF_TV) and (
            chosen := next((p for p, actions in wants.items() if ACTION_TV in actions), None)
        ):
            self._request_tv(chosen)

    def _any_state(self, option: str, state: str) -> bool:
        """Đúng khi có ít nhất một thực thể ở trạng thái đó, hoặc không chọn thực thể nào."""
        entities = self.options.get(option)
        return not entities or any(self.hass.states.is_state(e, state) for e in entities)

    # --- TV ---

    @callback
    def _cancel_wait(self) -> None:
        if self._stop_waiting:
            self._stop_waiting()
            self._stop_waiting = None

    @callback
    def _request_tv(self, programme: Programme) -> None:
        self._cancel_wait()
        if self._any_state(CONF_PRESENCE, STATE_ON):
            self._tune(programme)
            return
        if not (minutes := self.options[CONF_WAIT]):
            return

        @callback
        def _presence(event: Event[EventStateChangedData]) -> None:
            if (new := event.data["new_state"]) and new.state == STATE_ON:
                self._cancel_wait()
                self._tune(programme)

        @callback
        def _expired(_: datetime) -> None:
            self._cancel_wait()

        stops = [
            async_track_state_change_event(self.hass, self.options[CONF_PRESENCE], _presence),
            async_call_later(self.hass, timedelta(minutes=minutes), _expired),
        ]
        self._stop_waiting = lambda: [stop() for stop in stops] and None

    @callback
    def _tune(self, programme: Programme) -> None:
        tv = self.hass.states.get(self.options[CONF_TV])
        source = self.coordinator.channel_name(programme.channel)
        sources = (tv.attributes.get(ATTR_INPUT_SOURCE_LIST) if tv else None) or []
        source = next((s for s in sources if s.casefold() == source.casefold()), source)
        last, self._tuned = self._tuned, programme
        if (
            last
            and last.channel == programme.channel
            and last.stop == programme.start
            and tv
            and tv.state not in OFF_STATES
            and tv.attributes.get(ATTR_INPUT_SOURCE) == source
        ):
            return  # đang xem tiếp đúng kênh đó, bấm lại chỉ làm gián đoạn
        if self._task and not self._task.done():
            self._task.cancel()
        self._task = self.entry.async_create_background_task(
            self.hass, self._select(source), f"{DOMAIN} tune"
        )

    async def _select(self, source: str) -> None:
        for name in filter(None, (self.options.get(CONF_PRE_SOURCE), source)):
            await self._call(
                "media_player",
                "select_source",
                {ATTR_ENTITY_ID: self.options[CONF_TV], ATTR_INPUT_SOURCE: name},
            )

    # --- Loa và điện thoại ---

    async def _announce(self, programme: Programme, actions: set[str]) -> None:
        channel = self.coordinator.channel_name(programme.channel)
        if ACTION_PHONE in actions:
            for phone in self.options.get(CONF_PHONES, []):
                await self._call(
                    "notify",
                    phone,
                    {
                        "title": f"📺 {channel} · {programme.start:%H:%M}",
                        "message": programme.name,
                        "data": {"tag": f"{DOMAIN}_{programme.channel}"},
                    },
                )
        if ACTION_SPEAKER in actions and (speakers := self.options.get(CONF_SPEAKERS)):
            message = f"Đến giờ chiếu {programme.spoken}, trên kênh {channel}."
            if script := self.options.get(CONF_TTS_SCRIPT):
                await self._call(
                    "script",
                    "turn_on",
                    {
                        ATTR_ENTITY_ID: script,
                        "variables": {"message": message, "loa": speakers},
                    },
                )
            else:
                await self._call(
                    "tts",
                    "speak",
                    {
                        ATTR_ENTITY_ID: self.options[CONF_TTS_ENGINE],
                        "media_player_entity_id": speakers,
                        "message": message,
                    },
                )

    async def _call(self, domain: str, service: str, data: dict[str, Any]) -> None:
        try:
            await self.hass.services.async_call(domain, service, data, blocking=True)
        except Exception:  # một kênh báo hỏng không được chặn kênh khác
            _LOGGER.exception("Không gọi được %s.%s", domain, service)
