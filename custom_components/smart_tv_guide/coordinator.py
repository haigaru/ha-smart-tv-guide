"""Tải lịch, giữ lịch khi mất mạng và báo đúng lúc chương trình đổi."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from aiohttp import ClientError, ClientSession, ClientTimeout
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_point_in_time
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    API_URL,
    CONF_CHANNELS,
    DOMAIN,
    MAX_LATE,
    RETRY_INTERVAL,
    UPDATE_INTERVAL,
)
from .guide import Programme, parse_programmes

_LOGGER = logging.getLogger(__name__)
TIMEOUT = ClientTimeout(total=30)
API_ERRORS = (ClientError, TimeoutError, ValueError, KeyError, TypeError, AttributeError)

type GuideConfigEntry = ConfigEntry[GuideCoordinator]
type Rows = dict[str, dict[str, list[dict[str, Any]]]]  # kênh -> ngày -> chương trình


async def async_fetch_channels(session: ClientSession) -> dict[str, str]:
    """Mã kênh và tên kênh."""
    async with session.get(f"{API_URL}/channels", timeout=TIMEOUT) as response:
        response.raise_for_status()
        rows = (await response.json())["data"]
    return {row["id"]: row["name"] for row in rows if row.get("enabled", True)}


async def _async_fetch_day(session: ClientSession, channel: str, day: str) -> list[dict[str, Any]]:
    params = {"channel": channel, "date": day}
    async with session.get(f"{API_URL}/guide", params=params, timeout=TIMEOUT) as response:
        response.raise_for_status()
        rows = (await response.json())["data"]
    keep = ("start", "stop", "title", "description", "thumbnail")
    return [{key: row.get(key) for key in keep} for row in rows]


def guide_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    return Store(hass, 1, f"{DOMAIN}.{entry_id}")


class GuideCoordinator(DataUpdateCoordinator[dict[str, list[Programme]]]):
    config_entry: GuideConfigEntry

    def __init__(self, hass: HomeAssistant, entry: GuideConfigEntry) -> None:
        super().__init__(
            hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=UPDATE_INTERVAL
        )
        self.names: dict[str, str] = {}
        self.on_start: Callable[[list[Programme]], None] | None = None
        self._rows: Rows = {}
        self._store = guide_store(hass, entry.entry_id)
        self._last_tick = dt_util.utcnow()
        self._cancel_tick: Callable[[], None] | None = None
        entry.async_on_unload(self._stop)

    async def _async_setup(self) -> None:
        if stored := await self._store.async_load():
            self.names = stored["names"]
            self._rows = stored["rows"]

    async def _async_update_data(self) -> dict[str, list[Programme]]:
        session = async_get_clientsession(self.hass)
        channels = self.config_entry.options[CONF_CHANNELS]
        today = dt_util.now().date()
        days = [today.isoformat(), (today + timedelta(days=1)).isoformat()]
        error: Exception | None = None
        try:
            self.names = await async_fetch_channels(session)
        except API_ERRORS as err:
            error = err
        rows: Rows = {}
        for channel in channels:
            old = self._rows.get(channel, {})
            rows[channel] = {}
            for day in days:
                fetched = []
                try:
                    fetched = await _async_fetch_day(session, channel, day)
                except API_ERRORS as err:
                    if day == days[0]:  # lịch ngày mai có thể chưa công bố
                        error = err
                # Ngày nào tải hỏng hoặc trống thì giữ lịch đã có của ngày đó.
                rows[channel][day] = fetched or old.get(day, [])
        self.update_interval = RETRY_INTERVAL if error else UPDATE_INTERVAL
        if error and not any(rows[channel][days[0]] for channel in channels):
            raise UpdateFailed(f"Không tải được lịch truyền hình: {error!r}") from error
        if error:
            _LOGGER.warning("Tải lịch truyền hình lỗi, đang dùng lịch đã lưu: %r", error)
        self._rows = rows
        await self._store.async_save({"names": self.names, "rows": rows})
        return {
            channel: parse_programmes(channel, [row for day in days for row in rows[channel][day]])
            for channel in channels
        }

    def channel_name(self, channel: str) -> str:
        return self.names.get(channel, channel)

    def current(self, channel: str) -> Programme | None:
        now = dt_util.utcnow()
        # Lấy cái bắt đầu muộn nhất, phòng khi giờ hai chương trình chồng lên nhau.
        return next(
            (p for p in reversed(self.data.get(channel, [])) if p.start <= now < p.stop), None
        )

    def upcoming(self, channel: str) -> Programme | None:
        now = dt_util.utcnow()
        return next((p for p in self.data.get(channel, []) if p.start > now), None)

    # --- Nhịp theo giờ chiếu ---

    @callback
    def async_start(self) -> None:
        """Gọi sau lần tải đầu; chương trình đang chiếu dở lúc này không bị nhắc lại."""
        self._last_tick = dt_util.utcnow()
        self.config_entry.async_on_unload(self.async_add_listener(self._schedule))
        self._schedule()

    @callback
    def _stop(self) -> None:
        if self._cancel_tick:
            self._cancel_tick()
            self._cancel_tick = None

    @callback
    def _schedule(self) -> None:
        self._stop()
        # Tính từ nhịp trước, để mốc rơi đúng lúc đang tải lịch không bị bỏ sót.
        moments = {
            at
            for programmes in self.data.values()
            for programme in programmes
            for at in (programme.start, programme.stop)
            if at > self._last_tick
        }
        if moments:
            self._cancel_tick = async_track_point_in_time(self.hass, self._tick, min(moments))

    @callback
    def _tick(self, _: datetime) -> None:
        self._cancel_tick = None
        now = dt_util.utcnow()
        since = max(self._last_tick, now - MAX_LATE)
        self._last_tick = now
        started = [
            programme
            for programmes in self.data.values()
            for programme in programmes
            if since < programme.start <= now
        ]
        self.async_update_listeners()  # cập nhật cảm biến và hẹn nhịp kế tiếp
        if started and self.on_start:
            self.on_start(started)
