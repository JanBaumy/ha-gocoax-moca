"""Base classes for network and adapter entities."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import GoCoaxCoordinator
from .models import MocaNode


def _network_key(entry: ConfigEntry) -> str:
    return f"net_{entry.unique_id or entry.entry_id}"


def network_device_info(entry: ConfigEntry) -> DeviceInfo:
    """Device info of the service device that stands for the whole network."""
    return DeviceInfo(
        identifiers={(DOMAIN, _network_key(entry))},
        translation_key="network",
        manufacturer="GoCoax",
        model="MoCA 2.5 network",
    )


class GoCoaxNetworkEntity(CoordinatorEntity[GoCoaxCoordinator]):
    """Entity on the device that stands for the MoCA network as a whole."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: GoCoaxCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{_network_key(entry)}_{key}"
        self._attr_device_info = network_device_info(entry)


class GoCoaxNodeEntity(CoordinatorEntity[GoCoaxCoordinator]):
    """Entity on a single adapter.

    Identity is tied to the MAC address, not to the MoCA node ID: node IDs are
    not stable across reboots, and the network coordinator role moves around.
    """

    _attr_has_entity_name = True

    def __init__(self, coordinator: GoCoaxCoordinator, mac: str, key: str) -> None:
        super().__init__(coordinator)
        self._mac = mac
        self._attr_unique_id = f"{mac}_{key}"
        node = coordinator.data.nodes[mac]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, mac)},
            connections={(CONNECTION_NETWORK_MAC, node.mac_pretty)},
            translation_key="adapter",
            translation_placeholders={"mac": node.mac_pretty},
            manufacturer="GoCoax",
            model="MXL371x",
            via_device_id=coordinator.network_device_id,
        )

    @property
    def node(self) -> MocaNode | None:
        return self.coordinator.data.nodes.get(self._mac)

    @property
    def available(self) -> bool:
        """A node that drops out of the network becomes unavailable."""
        return super().available and self.node is not None
