"""Cảm biến đang chiếu và sắp chiếu của từng kênh."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_CHANNELS
from .coordinator import GuideConfigEntry
from .entity import GuideEntity
from .guide import Programme


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GuideConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(
        ProgrammeSensor(entry.runtime_data, key, channel)
        for channel in entry.options[CONF_CHANNELS]
        for key in ("current", "next")
    )


class ProgrammeSensor(GuideEntity, SensorEntity):
    _attr_icon = "mdi:television-guide"

    @property
    def _programme(self) -> Programme | None:
        if self.translation_key == "current":
            return self.coordinator.current(self._channel)
        return self.coordinator.upcoming(self._channel)

    @property
    def native_value(self) -> str | None:
        return programme.name[:255] if (programme := self._programme) else None

    @property
    def entity_picture(self) -> str | None:
        return programme.thumbnail if (programme := self._programme) else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        if not (programme := self._programme):
            return {}
        return {
            "title": programme.title,
            "description": programme.description,
            "start": programme.start.isoformat(),
            "stop": programme.stop.isoformat(),
        }
