"""Vokabeltrainer: learn vocabulary by voice in a Home Assistant panel."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util

from .const import (
    CONF_LEARNERS,
    CONF_NOTIFY_ENTITY,
    DOMAIN,
    EVENT_GOAL_REACHED,
    EVENT_REWARD_REDEEMED,
    EVENT_SESSION_FINISHED,
    PANEL_COMPONENT,
    PANEL_URL_PATH,
    SIGNAL_UPDATED,
    STATIC_URL,
    STORAGE_KEY,
    STORAGE_VERSION,
    VERSION,
)
from .manager import Manager, VokabelError
from .websocket_api import async_register_websocket

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type VokabelConfigEntry = ConfigEntry[Manager]

SERVICE_ADD_WORDS = "add_words"
SERVICE_SET_LESSON_ACTIVE = "set_lesson_active"
SERVICE_GET_LESSONS = "get_lessons"

ADD_WORDS_SCHEMA = vol.Schema(
    {
        vol.Required("lesson"): cv.string,
        vol.Required("words"): vol.All(
            cv.ensure_list,
            [
                vol.Schema(
                    {
                        vol.Required("de"): cv.string,
                        vol.Required("en"): cv.string,
                        vol.Optional("example"): cv.string,
                    }
                )
            ],
        ),
        vol.Optional("active"): cv.boolean,
    }
)
SET_ACTIVE_SCHEMA = vol.Schema(
    {vol.Required("lesson"): cv.string, vol.Required("active"): cv.boolean}
)
GET_LESSONS_SCHEMA = vol.Schema({vol.Optional("lesson"): cv.string})


@callback
def get_manager(hass: HomeAssistant) -> Manager:
    """Return the manager of the loaded config entry."""
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if not entries:
        raise HomeAssistantError("Der Vokabeltrainer ist nicht eingerichtet.")
    return entries[0].runtime_data


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register what exists once: static files, WebSocket API, actions."""
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(
                STATIC_URL, str(Path(__file__).parent / "frontend"), cache_headers=False
            )
        ]
    )
    async_register_websocket(hass)

    async def _require_admin(call: ServiceCall) -> None:
        if call.context.user_id is None:
            return
        user = await hass.auth.async_get_user(call.context.user_id)
        if user is None or not user.is_admin:
            raise Unauthorized(context=call.context)

    async def add_words(call: ServiceCall) -> ServiceResponse:
        await _require_admin(call)
        try:
            return get_manager(hass).add_words_by_name(
                call.data["lesson"], call.data["words"], call.data.get("active")
            )
        except VokabelError as err:
            raise HomeAssistantError(str(err)) from err

    async def set_lesson_active(call: ServiceCall) -> None:
        await _require_admin(call)
        manager = get_manager(hass)
        lesson = manager.find_lesson(call.data["lesson"])
        if lesson is None:
            raise HomeAssistantError(f"Lektion „{call.data['lesson']}“ nicht gefunden.")
        manager.save_lesson(lesson["id"], active=call.data["active"])

    async def get_lessons(call: ServiceCall) -> ServiceResponse:
        await _require_admin(call)
        manager = get_manager(hass)
        wanted = call.data.get("lesson")
        lessons = []
        for lesson in manager.data["lessons"].values():
            words = [
                {"de": w["de"], "en": w["en"]}
                | ({"example": w["example"]} if w.get("example") else {})
                for w in manager.data["words"].values()
                if w["lesson_id"] == lesson["id"]
            ]
            entry: dict[str, Any] = {
                "name": lesson["name"],
                "active": lesson["active"],
                "word_count": len(words),
            }
            if wanted:
                if lesson["name"].strip().lower() != wanted.strip().lower():
                    continue
                entry["words"] = words
            lessons.append(entry)
        return {"lessons": lessons}

    hass.services.async_register(
        DOMAIN,
        SERVICE_ADD_WORDS,
        add_words,
        ADD_WORDS_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SET_LESSON_ACTIVE, set_lesson_active, SET_ACTIVE_SCHEMA
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_LESSONS,
        get_lessons,
        GET_LESSONS_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: VokabelConfigEntry) -> bool:
    """Load the data and show the panel."""
    store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)

    @callback
    def changed() -> None:
        store.async_delay_save(lambda: manager.data, 2)
        async_dispatcher_send(hass, SIGNAL_UPDATED)

    @callback
    def announce(kind: str, data: dict[str, Any]) -> None:
        hass.async_create_task(_async_announce(hass, entry, kind, data))

    manager = Manager(
        await store.async_load(), now=dt_util.now, on_change=changed, on_event=announce
    )
    entry.runtime_data = manager

    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL_PATH,
        webcomponent_name=PANEL_COMPONENT,
        sidebar_title="Vokabeln",
        sidebar_icon="mdi:translate",
        module_url=f"{STATIC_URL}/panel.js?v={VERSION}",
        require_admin=False,
        config={},
    )

    @callback
    def new_day(_now: Any) -> None:
        async_dispatcher_send(hass, SIGNAL_UPDATED)

    entry.async_on_unload(
        async_track_time_change(hass, new_day, hour=0, minute=0, second=10)
    )
    entry.async_on_unload(entry.add_update_listener(_async_reload))

    async def _flush() -> None:
        await store.async_save(manager.data)

    entry.async_on_unload(_flush)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_reload(hass: HomeAssistant, entry: VokabelConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: VokabelConfigEntry) -> bool:
    """Remove the panel and the sensors."""
    frontend.async_remove_panel(hass, PANEL_URL_PATH)
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_user_name(hass: HomeAssistant, user_id: str) -> str:
    """Return the display name of a Home Assistant user."""
    user = await hass.auth.async_get_user(user_id)
    return user.name if user and user.name else "Unbekannt"


def learner_user_ids(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, str]:
    """Map the user id of every configured learner to the person entity."""
    result = {}
    for entity_id in entry.options.get(CONF_LEARNERS, []):
        state = hass.states.get(entity_id)
        if state and (user_id := state.attributes.get("user_id")):
            result[user_id] = entity_id
    return result


async def _async_announce(
    hass: HomeAssistant, entry: ConfigEntry, kind: str, data: dict[str, Any]
) -> None:
    """Fire an event for automations and tell the parent, if configured."""
    name = await async_user_name(hass, data["user_id"])
    payload = {**data, "name": name}
    message = None
    if kind == "session":
        hass.bus.async_fire(EVENT_SESSION_FINISHED, payload)
    elif kind == "goal":
        hass.bus.async_fire(EVENT_GOAL_REACHED, payload)
        days = data["streak"]
        message = (
            f"{name} hat das Tagesziel erreicht "
            f"({days} {'Tag' if days == 1 else 'Tage'} in Folge)."
        )
    elif kind == "redeemed":
        hass.bus.async_fire(EVENT_REWARD_REDEEMED, payload)
        message = (
            f"{name} möchte eine Belohnung einlösen: {data['name']} "
            f"({data['cost']} Punkte). Bitte im Vokabeltrainer bestätigen."
        )
    notify_entity = entry.options.get(CONF_NOTIFY_ENTITY)
    if not message or not notify_entity:
        return
    try:
        await hass.services.async_call(
            "notify",
            "send_message",
            {"entity_id": notify_entity, "title": "Vokabeltrainer", "message": message},
            blocking=True,
        )
    except Exception:  # noqa: BLE001 - a failed push must not break learning
        _LOGGER.warning("Benachrichtigung an %s fehlgeschlagen", notify_entity)
