"""Link and node status."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import GoCoaxConfigEntry, GoCoaxCoordinator
from .entity import GoCoaxNetworkEntity, GoCoaxNodeEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GoCoaxConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    known: set[str] = set()

    async_add_entities([GoCoaxLinkSensor(coordinator)])

    @callback
    def _add_new_nodes() -> None:
        new = set(coordinator.data.nodes) - known
        if not new:
            return
        known.update(new)
        async_add_entities(GoCoaxNodeOnlineSensor(coordinator, mac) for mac in new)

    _add_new_nodes()
    entry.async_on_unload(coordinator.async_add_listener(_add_new_nodes))


class GoCoaxLinkSensor(GoCoaxNetworkEntity, BinarySensorEntity):
    """MoCA link of the network."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_translation_key = "link"

    def __init__(self, coordinator: GoCoaxCoordinator) -> None:
        super().__init__(coordinator, "link")

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.link_up


class GoCoaxNodeOnlineSensor(GoCoaxNodeEntity, BinarySensorEntity):
    """Is this adapter visible in the MoCA network?

    When it disappears, the entity stays and turns 'off': a node that is gone
    for ten minutes because of a cable problem should keep its history.
    """

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_translation_key = "node_online"

    def __init__(self, coordinator: GoCoaxCoordinator, mac: str) -> None:
        super().__init__(coordinator, mac, "online")

    @property
    def available(self) -> bool:
        # Deliberately not the base class: here the absence of the node is the
        # information itself, not a reason to become unavailable.
        return self.coordinator.last_update_success

    @property
    def is_on(self) -> bool:
        return self._mac in self.coordinator.data.nodes
