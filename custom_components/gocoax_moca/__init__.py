"""GoCoax MoCA integration for Home Assistant."""

from __future__ import annotations

from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import GoCoaxClient
from .const import CONF_PEERS, CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
from .coordinator import GoCoaxConfigEntry, GoCoaxCoordinator
from .entity import network_device_info

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: GoCoaxConfigEntry) -> None:
    """Set up a config entry; one entry covers a whole MoCA network."""
    session = async_get_clientsession(hass)
    username = entry.data[CONF_USERNAME]
    password = entry.data[CONF_PASSWORD]

    # The host configured first goes first; the peers serve as failover and
    # additionally provide their own Ethernet counters.
    hosts = [entry.data[CONF_HOST]]
    hosts += [h for h in entry.data.get(CONF_PEERS, {}).values() if h not in hosts]
    clients = [GoCoaxClient(session, host, username, password) for host in hosts]

    scan_interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
    coordinator = GoCoaxCoordinator(hass, entry, clients, scan_interval)
    await coordinator.async_config_entry_first_refresh()

    # Register the network device up front: the adapter devices link to it by
    # its registry id (via_device_id), which only exists once it is created.
    network_device = dr.async_get(hass).async_get_or_create_from_info(
        config_entry_id=entry.entry_id, device_info=network_device_info(entry)
    )
    coordinator.network_device_id = network_device.id

    entry.runtime_data = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)


async def async_unload_entry(hass: HomeAssistant, entry: GoCoaxConfigEntry) -> None:
    """Unload a config entry."""
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)


async def _async_reload_entry(hass: HomeAssistant, entry: GoCoaxConfigEntry) -> None:
    """Reload after an options change (polling interval, peer hosts)."""
    await hass.config_entries.async_reload(entry.entry_id)
