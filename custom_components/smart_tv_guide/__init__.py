"""Lịch truyền hình Việt Nam: đang chiếu gì, nhắc và chuyển kênh khi có chương trình yêu thích."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import GuideConfigEntry, GuideCoordinator, guide_store
from .reminder import Reminder

PLATFORMS = [Platform.CALENDAR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: GuideConfigEntry) -> bool:
    entry.runtime_data = coordinator = GuideCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    Reminder(hass, entry, coordinator)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    coordinator.async_start()
    # Chạy cả khi đổi cấu hình lẫn khi thêm, sửa, xóa chương trình yêu thích.
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: GuideConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: GuideConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: GuideConfigEntry) -> None:
    await guide_store(hass, entry.entry_id).async_remove()
