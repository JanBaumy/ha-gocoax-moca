"""End-to-end setup: load the entry, check the entities, nodes come and go."""

from __future__ import annotations

from unittest.mock import patch

from aiohttp import ClientError
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from pytest_homeassistant.common import MockConfigEntry

from custom_components.gocoax_moca.const import CONF_PEERS, DOMAIN

MAC_A_NORM = "94cc0400aa01"
MAC_B_NORM = "94cc0400aa02"


async def _setup(hass, clients):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=MAC_A_NORM,
        data={
            CONF_HOST: "192.0.2.10",
            CONF_USERNAME: "admin",
            CONF_PASSWORD: "gocoax",
            CONF_PEERS: {MAC_B_NORM: "192.0.2.11"},
        },
    )
    entry.add_to_hass(hass)

    with patch(
        "custom_components.gocoax_moca.GoCoaxClient",
        side_effect=lambda session, host, user, pw: clients[host],
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry


async def test_entry_loads_and_creates_entities(hass, fake_clients, entity_registry):
    entry = await _setup(hass, fake_clients)
    assert entry.state is ConfigEntryState.LOADED

    entities = {
        e.unique_id: e
        for e in entity_registry.entities.get_entries_for_config_entry_id(
            entry.entry_id
        )
    }

    # Network device
    assert f"net_{MAC_A_NORM}_link" in entities
    assert f"net_{MAC_A_NORM}_node_count" in entities
    # Adapter devices, both adapters
    assert f"{MAC_A_NORM}_gcd" in entities
    assert f"{MAC_B_NORM}_gcd" in entities
    # Directional PHY rates, no node IDs in the unique_id
    assert f"{MAC_A_NORM}_{MAC_B_NORM}_phy_nper" in entities
    assert f"{MAC_B_NORM}_{MAC_A_NORM}_phy_nper" in entities
    # VLPER is disabled by default
    assert entities[f"{MAC_A_NORM}_{MAC_B_NORM}_phy_vlper"].disabled_by is not None
    # Error counters are enabled by default, the good counters are not
    assert entities[f"{MAC_A_NORM}_rx_bad"].disabled_by is None
    assert entities[f"{MAC_A_NORM}_rx_good"].disabled_by is not None


async def test_adapters_hang_off_the_network_device(hass, fake_clients, device_registry):
    """Devices are found by MAC and linked to the network device by registry id."""
    entry = await _setup(hass, fake_clients)

    network = device_registry.async_get_device_by_identifier(
        (DOMAIN, f"net_{MAC_A_NORM}"), entry.entry_id
    )
    assert network is not None
    assert network.name == "MoCA network"

    for mac in (MAC_A_NORM, MAC_B_NORM):
        adapter = device_registry.async_get_device_by_identifier(
            (DOMAIN, mac), entry.entry_id
        )
        assert adapter is not None
        assert adapter.via_device_id == network.id
        assert adapter.name.startswith("MoCA adapter ")


async def test_states_match_the_recorded_hardware(hass, fake_clients):
    await _setup(hass, fake_clients)

    link = hass.states.get("binary_sensor.moca_network_link")
    assert link is not None and link.state == "on"

    rates = [
        s for s in hass.states.async_all("sensor") if s.attributes.get("device_class") == "data_rate"
    ]
    values = sorted(int(s.state) for s in rates if s.state not in ("unknown", "unavailable"))
    # Two GCD values (~590) and two directional PHY rates (~1200).
    assert values[-1] > 1100
    assert values[0] < 700


async def test_dead_peer_makes_its_counters_unavailable(hass, fake_clients, entity_registry):
    """The core of the availability logic: unavailable, not 0."""
    fake_clients["192.0.2.11"].frame_fail = ClientError("dead")
    await _setup(hass, fake_clients)

    # Entity IDs depend on the translations, so resolve them through the
    # registry instead of guessing them.
    dead_id = entity_registry.async_get_entity_id("sensor", DOMAIN, f"{MAC_B_NORM}_rx_bad")
    assert dead_id is not None
    assert hass.states.get(dead_id).state == "unavailable"

    alive_id = entity_registry.async_get_entity_id("sensor", DOMAIN, f"{MAC_A_NORM}_rx_bad")
    assert hass.states.get(alive_id).state == "0"


async def test_unload(hass, fake_clients):
    entry = await _setup(hass, fake_clients)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
