"""Sensors with the progress of every configured learner."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import learner_user_ids
from .const import DOMAIN, SIGNAL_UPDATED
from .manager import Manager


@dataclass(frozen=True, kw_only=True)
class VokabelSensorDescription(SensorEntityDescription):
    """Describes one number taken from the learner's stats."""

    value: Callable[[dict[str, Any]], int]


SENSORS = (
    VokabelSensorDescription(
        key="points", name="Punkte", icon="mdi:star-circle",
        native_unit_of_measurement="Punkte", value=lambda s: s["points"],
    ),
    VokabelSensorDescription(
        key="due", name="Fällige Vokabeln", icon="mdi:cards-outline",
        native_unit_of_measurement="Vokabeln", value=lambda s: s["due"],
    ),
    VokabelSensorDescription(
        key="today", name="Heute richtig", icon="mdi:check-circle-outline",
        native_unit_of_measurement="Vokabeln",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value=lambda s: s["today_correct"],
    ),
    VokabelSensorDescription(
        key="streak", name="Serie", icon="mdi:fire",
        native_unit_of_measurement="Tage", value=lambda s: s["streak"],
    ),
    VokabelSensorDescription(
        key="level", name="Level", icon="mdi:trophy-outline",
        value=lambda s: s["level"],
    ),
    VokabelSensorDescription(
        key="mastered", name="Gelernte Vokabeln", icon="mdi:school-outline",
        native_unit_of_measurement="Vokabeln", value=lambda s: s["mastered"],
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the sensors of every configured learner."""
    manager: Manager = entry.runtime_data
    entities = []
    for user_id, person_entity in learner_user_ids(hass, entry).items():
        state = hass.states.get(person_entity)
        name = state.name if state else person_entity
        entities.extend(
            VokabelSensor(manager, user_id, name, description) for description in SENSORS
        )
    async_add_entities(entities)


class VokabelSensor(SensorEntity):
    """One number of one learner."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    entity_description: VokabelSensorDescription

    def __init__(
        self,
        manager: Manager,
        user_id: str,
        learner_name: str,
        description: VokabelSensorDescription,
    ) -> None:
        """Initialize."""
        self._manager = manager
        self._user_id = user_id
        self.entity_description = description
        self._attr_unique_id = f"{user_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, user_id)},
            name=f"Vokabeltrainer {learner_name}",
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        """Follow changes of the data."""
        self.async_on_remove(
            async_dispatcher_connect(self.hass, SIGNAL_UPDATED, self._updated)
        )

    @callback
    def _updated(self) -> None:
        self.async_write_ha_state()

    @property
    def native_value(self) -> int:
        """Return the number."""
        return self.entity_description.value(self._manager.stats(self._user_id))

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Add the daily goal to the sensor that counts towards it."""
        if self.entity_description.key != "today":
            return None
        stats = self._manager.stats(self._user_id)
        return {"tagesziel": stats["daily_goal"], "ziel_erreicht": stats["goal_reached"]}
