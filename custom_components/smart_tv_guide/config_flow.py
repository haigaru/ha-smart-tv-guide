"""Cài đặt và quản lý chương trình yêu thích bằng giao diện."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector as sel
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    ACTIONS,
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
from .coordinator import API_ERRORS, async_fetch_channels
from .guide import choices


def _entity(domain: str | list[str], multiple: bool = False) -> sel.EntitySelector:
    return sel.EntitySelector(sel.EntitySelectorConfig(domain=domain, multiple=multiple))


def _select(options: list[Any], **kwargs: Any) -> sel.SelectSelector:
    return sel.SelectSelector(sel.SelectSelectorConfig(options=options, multiple=True, **kwargs))


def _channel_select(channels: dict[str, str]) -> sel.SelectSelector:
    return _select(
        [sel.SelectOptionDict(value=key, label=name) for key, name in channels.items()],
        mode=sel.SelectSelectorMode.DROPDOWN,
    )


def _settings_schema(hass: HomeAssistant, channels: dict[str, str]) -> vol.Schema:
    phones = sorted(
        name
        for name in hass.services.async_services_for_domain("notify")
        if name.startswith("mobile_app_")
    )
    return vol.Schema(
        {
            vol.Required(CONF_CHANNELS): _channel_select(channels),
            vol.Optional(CONF_TV): _entity("media_player"),
            vol.Optional(CONF_PRE_SOURCE): sel.TextSelector(),
            vol.Optional(CONF_PEOPLE): _entity(["person", "device_tracker"], multiple=True),
            vol.Optional(CONF_PRESENCE): _entity("binary_sensor", multiple=True),
            vol.Required(CONF_WAIT, default=10): vol.All(
                sel.NumberSelector(
                    sel.NumberSelectorConfig(
                        min=0, max=60, step=1, mode="box", unit_of_measurement="min"
                    )
                ),
                vol.Coerce(int),
            ),
            vol.Optional(CONF_SPEAKERS): _entity("media_player", multiple=True),
            vol.Optional(CONF_TTS_SCRIPT): _entity("script"),
            vol.Optional(CONF_TTS_ENGINE): _entity("tts"),
            # custom_value: điện thoại đã lưu nhưng đang vắng mặt vẫn hợp lệ.
            vol.Optional(CONF_PHONES): _select(phones, custom_value=True),
        }
    )


def _errors(user_input: dict[str, Any]) -> dict[str, str]:
    errors = {}
    if not user_input[CONF_CHANNELS]:
        errors[CONF_CHANNELS] = "channel_required"
    if user_input.get(CONF_SPEAKERS) and not (
        user_input.get(CONF_TTS_SCRIPT) or user_input.get(CONF_TTS_ENGINE)
    ):
        errors[CONF_TTS_ENGINE] = "tts_required"
    return errors


class GuideConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1
    _channels: dict[str, str] | None = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if self._channels is None:
            try:
                self._channels = await async_fetch_channels(async_get_clientsession(self.hass))
            except API_ERRORS:
                return self.async_abort(reason="cannot_connect")
        errors = {}
        if user_input is not None and not (errors := _errors(user_input)):
            return self.async_create_entry(title="Lịch truyền hình", data={}, options=user_input)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                _settings_schema(self.hass, self._channels), user_input or {}
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> GuideOptionsFlow:
        return GuideOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        return {SUBENTRY_FAVORITE: FavoriteFlow}


def _known_channels(entry: ConfigEntry) -> dict[str, str]:
    """Tên các kênh lấy từ lần tải gần nhất, kèm mọi kênh đang dùng."""
    names = entry.runtime_data.names if entry.state is ConfigEntryState.LOADED else {}
    return {**{key: key for key in entry.options[CONF_CHANNELS]}, **names}


class GuideOptionsFlow(OptionsFlow):
    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors = {}
        if user_input is not None and not (errors := _errors(user_input)):
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                _settings_schema(self.hass, _known_channels(self.config_entry)),
                user_input or self.config_entry.options,
            ),
            errors=errors,
        )


class FavoriteFlow(ConfigSubentryFlow):
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        return self._step("user", user_input, user_input or {})

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        return self._step(
            "reconfigure", user_input, user_input or self._get_reconfigure_subentry().data
        )

    def _schema(self, shown: Any) -> vol.Schema:
        entry = self._get_entry()
        names = _known_channels(entry)
        known: dict[str, str] = {}
        if entry.state is ConfigEntryState.LOADED:
            data = entry.runtime_data.data
            wanted = shown.get(CONF_CHANNELS) or data  # chỉ gợi ý theo kênh đã chọn
            known = choices((p for key in wanted for p in data.get(key, [])), names)
        return vol.Schema(
            {
                vol.Required(CONF_KEYWORDS): _select(
                    [sel.SelectOptionDict(value=k, label=label) for k, label in known.items()],
                    custom_value=True,
                    mode=sel.SelectSelectorMode.DROPDOWN,
                ),
                vol.Optional(CONF_EXCLUDE): sel.TextSelector(sel.TextSelectorConfig(multiple=True)),
                vol.Optional(CONF_CHANNELS): _channel_select(
                    {key: names[key] for key in entry.options[CONF_CHANNELS]}
                ),
                vol.Required(CONF_AFTER, default="17:00:00"): sel.TimeSelector(),
                vol.Required(CONF_BEFORE, default="23:00:00"): sel.TimeSelector(),
                vol.Required(CONF_ACTIONS, default=ACTIONS): _select(
                    ACTIONS, mode=sel.SelectSelectorMode.LIST, translation_key="action"
                ),
            }
        )

    def _step(
        self, step_id: str, user_input: dict[str, Any] | None, shown: Any
    ) -> SubentryFlowResult:
        errors = {}
        if user_input is not None:
            data = dict(user_input)
            for key in (CONF_KEYWORDS, CONF_EXCLUDE):  # từ trống sẽ khớp mọi chương trình
                data[key] = [t for word in data.get(key, []) if (t := " ".join(word.split()))]
            if data[CONF_KEYWORDS]:
                title = ", ".join(data[CONF_KEYWORDS])
                if step_id == "user":
                    return self.async_create_entry(title=title, data=data)
                return self.async_update_and_abort(
                    self._get_entry(), self._get_reconfigure_subentry(), title=title, data=data
                )
            errors[CONF_KEYWORDS] = "keyword_required"
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(self._schema(shown), shown),
            errors=errors,
        )
