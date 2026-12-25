"""WebSocket commands used by the panel."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.components.websocket_api import ActiveConnection
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv

from .const import (
    CONF_FOREIGN_LANGUAGE,
    CONF_STT_ENTITY,
    CONF_TTS_ENTITY,
    DEFAULT_FOREIGN_LANGUAGE,
    DOMAIN,
    NATIVE_LANGUAGE,
    VERSION,
)
from .manager import Manager, VokabelError

WORD = vol.Schema(
    {
        vol.Optional("id"): str,
        vol.Required("de"): str,
        vol.Required("en"): str,
        vol.Optional("example"): str,
    }
)


def _entry(hass: HomeAssistant):
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if not entries:
        raise HomeAssistantError("Der Vokabeltrainer ist nicht eingerichtet.")
    return entries[0]


def _foreign_language(hass: HomeAssistant) -> str:
    return _entry(hass).options.get(CONF_FOREIGN_LANGUAGE, DEFAULT_FOREIGN_LANGUAGE)


def _command(
    schema: dict[Any, Any], *, admin: bool = False
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Wrap a handler: resolve the manager and report errors to the panel."""

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        @callback
        def handler(
            hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
        ) -> None:
            try:
                manager: Manager = _entry(hass).runtime_data
                result = func(hass, connection, msg, manager)
            except (VokabelError, HomeAssistantError) as err:
                connection.send_error(msg["id"], "vokabeltrainer_error", str(err))
                return
            if hasattr(result, "__await__"):
                hass.async_create_task(_finish(connection, msg, result))
            else:
                connection.send_result(msg["id"], result)

        wrapped = websocket_api.websocket_command(schema)(handler)
        if admin:
            wrapped = websocket_api.require_admin(wrapped)
        wrapped._commands = True  # noqa: SLF001 - marker for registration
        return wrapped

    return decorator


async def _finish(connection: ActiveConnection, msg: dict[str, Any], result: Any) -> None:
    try:
        connection.send_result(msg["id"], await result)
    except (VokabelError, HomeAssistantError) as err:
        connection.send_error(msg["id"], "vokabeltrainer_error", str(err))


# ------------------------------------------------------------------- learner


@_command({vol.Required("type"): "vokabeltrainer/overview"})
def ws_overview(hass, connection, msg, manager: Manager) -> dict[str, Any]:
    """Everything the start page of a learner shows."""
    user_id = connection.user.id
    options = _entry(hass).options
    balance = manager.stats(user_id)["points"]
    return {
        "version": VERSION,
        "name": connection.user.name,
        "is_admin": connection.user.is_admin,
        "stats": manager.stats(user_id),
        "lessons": manager.lesson_summary(user_id, only_active=True),
        "history": manager.history(user_id, 7),
        "rewards": sorted(
            (
                {**reward, "affordable": balance >= reward["cost"]}
                for reward in manager.data["rewards"].values()
            ),
            key=lambda reward: reward["cost"],
        ),
        "redemptions": manager.redemptions(user_id, 10),
        "settings": manager.data["settings"],
        "speech": {
            "stt_entity": options.get(CONF_STT_ENTITY),
            "tts_entity": options.get(CONF_TTS_ENTITY),
            "foreign_language": _foreign_language(hass),
            "native_language": NATIVE_LANGUAGE,
        },
    }


@_command(
    {
        vol.Required("type"): "vokabeltrainer/session/start",
        vol.Optional("mode", default="due"): vol.In(["due", "new", "all", "hard"]),
        vol.Optional("lesson_ids"): [str],
        vol.Optional("size"): vol.All(int, vol.Range(min=1, max=50)),
    }
)
def ws_session_start(hass, connection, msg, manager: Manager) -> dict[str, Any]:
    """Start a round."""
    return manager.start_session(
        connection.user.id, msg["mode"], msg.get("lesson_ids"), msg.get("size")
    )


@_command(
    {
        vol.Required("type"): "vokabeltrainer/session/answer",
        vol.Required("session_id"): str,
        vol.Required("word_id"): str,
        vol.Required("text"): vol.All(str, vol.Length(max=200)),
        vol.Optional("final", default=True): bool,
    }
)
def ws_session_answer(hass, connection, msg, manager: Manager) -> dict[str, Any]:
    """Check an answer."""
    return manager.answer(
        connection.user.id,
        msg["session_id"],
        msg["word_id"],
        msg["text"],
        language=_foreign_language(hass),
        final=msg["final"],
    )


@_command(
    {
        vol.Required("type"): "vokabeltrainer/session/finish",
        vol.Required("session_id"): str,
    }
)
def ws_session_finish(hass, connection, msg, manager: Manager) -> dict[str, Any]:
    """Finish a round."""
    return manager.finish_session(connection.user.id, msg["session_id"])


@_command(
    {vol.Required("type"): "vokabeltrainer/reward/redeem", vol.Required("reward_id"): str}
)
def ws_reward_redeem(hass, connection, msg, manager: Manager) -> dict[str, Any]:
    """Redeem a reward."""
    return manager.redeem(connection.user.id, msg["reward_id"])


# --------------------------------------------------------------------- admin


@_command({vol.Required("type"): "vokabeltrainer/admin/get"}, admin=True)
async def ws_admin_get(hass, connection, msg, manager: Manager) -> dict[str, Any]:
    """Everything the parent pages show."""
    from . import async_user_name, learner_user_ids  # noqa: PLC0415

    configured = learner_user_ids(hass, _entry(hass))
    user_ids = list(dict.fromkeys([*configured, *manager.data["progress"]]))
    learners = []
    for user_id in user_ids:
        if user_id not in configured and not manager.data["progress"][user_id].get(
            "history"
        ):
            continue
        learners.append(
            {
                "user_id": user_id,
                "name": await async_user_name(hass, user_id),
                "configured": user_id in configured,
                "stats": manager.stats(user_id),
                "history": manager.history(user_id, 14),
                "hardest": manager.hardest_words(user_id),
                "lessons": manager.lesson_summary(user_id, only_active=False),
            }
        )
    names = {learner["user_id"]: learner["name"] for learner in learners}
    words: dict[str, list[dict[str, Any]]] = {}
    for word in manager.data["words"].values():
        words.setdefault(word["lesson_id"], []).append(
            {
                "id": word["id"],
                "de": word["de"],
                "en": word["en"],
                "example": word.get("example", ""),
            }
        )
    lessons = sorted(
        (
            {**lesson, "words": words.get(lesson["id"], [])}
            for lesson in manager.data["lessons"].values()
        ),
        key=lambda lesson: lesson["created"],
        reverse=True,
    )
    return {
        "lessons": lessons,
        "learners": learners,
        "rewards": sorted(manager.data["rewards"].values(), key=lambda r: r["cost"]),
        "redemptions": [
            {**row, "user_name": names.get(row["user_id"], "Unbekannt")}
            for row in manager.redemptions(None, 50)
        ],
        "settings": manager.data["settings"],
    }


@_command(
    {
        vol.Required("type"): "vokabeltrainer/admin/lesson/save",
        vol.Optional("lesson_id"): str,
        vol.Optional("name"): str,
        vol.Optional("active"): bool,
    },
    admin=True,
)
def ws_lesson_save(hass, connection, msg, manager: Manager) -> dict[str, Any]:
    """Create or change a lesson."""
    return manager.save_lesson(msg.get("lesson_id"), msg.get("name"), msg.get("active"))


@_command(
    {
        vol.Required("type"): "vokabeltrainer/admin/lesson/delete",
        vol.Required("lesson_id"): str,
    },
    admin=True,
)
def ws_lesson_delete(hass, connection, msg, manager: Manager) -> None:
    """Delete a lesson."""
    manager.delete_lesson(msg["lesson_id"])


@_command(
    {
        vol.Required("type"): "vokabeltrainer/admin/words/save",
        vol.Required("lesson_id"): str,
        vol.Required("words"): [WORD],
    },
    admin=True,
)
def ws_words_save(hass, connection, msg, manager: Manager) -> dict[str, int]:
    """Add or change words."""
    return manager.save_words(msg["lesson_id"], msg["words"])


@_command(
    {
        vol.Required("type"): "vokabeltrainer/admin/word/delete",
        vol.Required("word_id"): str,
    },
    admin=True,
)
def ws_word_delete(hass, connection, msg, manager: Manager) -> None:
    """Delete a word."""
    manager.delete_word(msg["word_id"])


@_command(
    {
        vol.Required("type"): "vokabeltrainer/admin/reward/save",
        vol.Optional("reward_id"): str,
        vol.Required("name"): str,
        vol.Required("cost"): vol.All(int, vol.Range(min=1, max=1000000)),
        vol.Optional("icon", default=""): str,
    },
    admin=True,
)
def ws_reward_save(hass, connection, msg, manager: Manager) -> dict[str, Any]:
    """Create or change a reward."""
    return manager.save_reward(msg.get("reward_id"), msg["name"], msg["cost"], msg["icon"])


@_command(
    {
        vol.Required("type"): "vokabeltrainer/admin/reward/delete",
        vol.Required("reward_id"): str,
    },
    admin=True,
)
def ws_reward_delete(hass, connection, msg, manager: Manager) -> None:
    """Delete a reward."""
    manager.delete_reward(msg["reward_id"])


@_command(
    {
        vol.Required("type"): "vokabeltrainer/admin/redemption/resolve",
        vol.Required("redemption_id"): str,
        vol.Required("status"): vol.In(["fulfilled", "rejected"]),
    },
    admin=True,
)
def ws_redemption_resolve(hass, connection, msg, manager: Manager) -> dict[str, Any]:
    """Confirm or reject a redemption."""
    return manager.resolve_redemption(msg["redemption_id"], msg["status"])


@_command(
    {
        vol.Required("type"): "vokabeltrainer/admin/settings/save",
        vol.Optional("daily_goal"): cv.positive_int,
        vol.Optional("session_size"): cv.positive_int,
        vol.Optional("direction"): str,
        vol.Optional("new_per_day"): cv.positive_int,
        vol.Optional("speak_examples"): bool,
    },
    admin=True,
)
def ws_settings_save(hass, connection, msg, manager: Manager) -> dict[str, Any]:
    """Change settings."""
    return manager.save_settings(
        {k: v for k, v in msg.items() if k not in ("id", "type")}
    )


@_command(
    {
        vol.Required("type"): "vokabeltrainer/admin/points/adjust",
        vol.Required("user_id"): str,
        vol.Required("delta"): vol.All(int, vol.Range(min=-100000, max=100000)),
    },
    admin=True,
)
def ws_points_adjust(hass, connection, msg, manager: Manager) -> dict[str, int]:
    """Give or take points."""
    return {"points": manager.adjust_points(msg["user_id"], msg["delta"])}


@callback
def async_register_websocket(hass: HomeAssistant) -> None:
    """Register every command of this module."""
    for item in list(globals().values()):
        if getattr(item, "_commands", False):
            websocket_api.async_register_command(hass, item)
