"""Config flow of the Vokabeltrainer."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector

from .const import (
    CONF_FOREIGN_LANGUAGE,
    CONF_LEARNERS,
    CONF_NOTIFY_ENTITY,
    CONF_STT_ENTITY,
    CONF_TTS_ENTITY,
    DEFAULT_FOREIGN_LANGUAGE,
    DOMAIN,
    FOREIGN_LANGUAGES,
)


def _first_entity(hass: HomeAssistant, domain: str) -> str | None:
    """Prefer the Home Assistant Cloud voice, else take any."""
    entity_ids = sorted(hass.states.async_entity_ids(domain))
    for entity_id in entity_ids:
        if "cloud" in entity_id:
            return entity_id
    return entity_ids[0] if entity_ids else None


def _schema(
    hass: HomeAssistant, current: dict[str, Any], *, suggest_voices: bool
) -> vol.Schema:
    """Build the form. `suggest_voices` prefills the voices on first setup."""

    def suggested(key: str, domain: str | None = None) -> dict[str, Any]:
        value = current.get(key)
        if value is None and domain and suggest_voices:
            value = _first_entity(hass, domain)
        return {"suggested_value": value} if value else {}

    return vol.Schema(
        {
            vol.Optional(
                CONF_LEARNERS, description=suggested(CONF_LEARNERS)
            ): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="person", multiple=True)
            ),
            vol.Required(
                CONF_FOREIGN_LANGUAGE,
                default=current.get(CONF_FOREIGN_LANGUAGE, DEFAULT_FOREIGN_LANGUAGE),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=FOREIGN_LANGUAGES,
                    translation_key=CONF_FOREIGN_LANGUAGE,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Optional(
                CONF_STT_ENTITY, description=suggested(CONF_STT_ENTITY, "stt")
            ): selector.EntitySelector(selector.EntitySelectorConfig(domain="stt")),
            vol.Optional(
                CONF_TTS_ENTITY, description=suggested(CONF_TTS_ENTITY, "tts")
            ): selector.EntitySelector(selector.EntitySelectorConfig(domain="tts")),
            vol.Optional(
                CONF_NOTIFY_ENTITY, description=suggested(CONF_NOTIFY_ENTITY)
            ): selector.EntitySelector(selector.EntitySelectorConfig(domain="notify")),
        }
    )


class VokabelConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up the single instance."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for learners and voices."""
        if user_input is not None:
            return self.async_create_entry(
                title="Vokabeltrainer", data={}, options=user_input
            )
        return self.async_show_form(
            step_id="user", data_schema=_schema(self.hass, {}, suggest_voices=True)
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return VokabelOptionsFlow()


class VokabelOptionsFlow(OptionsFlow):
    """Change learners and voices."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the same form as the setup."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=_schema(
                self.hass, dict(self.config_entry.options), suggest_voices=False
            ),
        )
