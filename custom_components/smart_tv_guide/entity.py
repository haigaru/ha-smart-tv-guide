"""Phần chung của các entity."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import GuideCoordinator


class GuideEntity(CoordinatorEntity[GuideCoordinator]):
    _attr_has_entity_name = True
    _attr_attribution = "epg.io.vn"

    def __init__(self, coordinator: GuideCoordinator, key: str, channel: str | None = None) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._channel = channel
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{channel or 'all'}_{key}"
        if channel:
            self._attr_translation_placeholders = {"channel": coordinator.channel_name(channel)}
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def available(self) -> bool:
        return bool(self.coordinator.data)  # mất mạng vẫn dùng lịch đã tải
