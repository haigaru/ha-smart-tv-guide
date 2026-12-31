"""Lịch của từng kênh và lịch các chương trình yêu thích."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import CONF_CHANNELS
from .coordinator import GuideConfigEntry, GuideCoordinator
from .entity import GuideEntity
from .guide import Programme
from .reminder import load_favorites


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GuideConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(
        [
            FavoriteCalendar(entry.runtime_data),
            *(
                GuideCalendar(entry.runtime_data, "schedule", channel)
                for channel in entry.options[CONF_CHANNELS]
            ),
        ]
    )


class GuideCalendar(GuideEntity, CalendarEntity):
    _attr_icon = "mdi:television-guide"

    def _programmes(self) -> list[Programme]:
        return self.coordinator.data.get(self._channel, [])

    def _event(self, programme: Programme) -> CalendarEvent:
        return CalendarEvent(
            start=programme.start,
            end=programme.stop,
            summary=programme.title,
            description=programme.description or None,
        )

    @property
    def event(self) -> CalendarEvent | None:
        now = dt_util.utcnow()
        return next((self._event(p) for p in self._programmes() if p.stop > now), None)

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        return [
            self._event(p) for p in self._programmes() if p.start < end_date and p.stop > start_date
        ]


class FavoriteCalendar(GuideCalendar):
    _attr_icon = "mdi:television-shimmer"

    def __init__(self, coordinator: GuideCoordinator) -> None:
        super().__init__(coordinator, "favorites")
        self._favorites = load_favorites(coordinator.config_entry)

    def _programmes(self) -> list[Programme]:
        found = [
            programme
            for programmes in self.coordinator.data.values()
            for programme in programmes
            if any(favorite.matches(programme) for favorite in self._favorites)
        ]
        return sorted(found, key=lambda programme: programme.start)

    def _event(self, programme: Programme) -> CalendarEvent:
        return CalendarEvent(
            start=programme.start,
            end=programme.stop,
            summary=f"{self.coordinator.channel_name(programme.channel)} · {programme.name}",
        )
