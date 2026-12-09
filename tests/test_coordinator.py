"""Tests of the coordinator: failover, error classification, availability."""

from __future__ import annotations

import pytest
from aiohttp import ClientError
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import (
    UpdateFailed,
    UpdateFailedUnreachable,
)
from pytest_homeassistant.common import MockConfigEntry

from custom_components.gocoax_moca.api import GoCoaxAuthError, GoCoaxError
from custom_components.gocoax_moca.const import DOMAIN
from custom_components.gocoax_moca.coordinator import GoCoaxCoordinator

from .conftest import MAC_A, MAC_B, FakeClient


def _entry(hass):
    entry = MockConfigEntry(domain=DOMAIN, unique_id="94cc0400aa01")
    entry.add_to_hass(hass)
    return entry


async def _make(hass, clients):
    """Setup plus first poll.

    async_config_entry_first_refresh() is only allowed during
    SETUP_IN_PROGRESS, hence the explicit two steps here.
    """
    coordinator = GoCoaxCoordinator(hass, _entry(hass), clients, 30)
    await coordinator._async_setup()
    await coordinator.async_refresh()
    return coordinator


async def test_network_data_is_decoded(hass):
    a = FakeClient("192.0.2.10", MAC_A)
    coordinator = await _make(hass, [a])

    net = coordinator.data
    assert net.link_up is True
    assert net.moca_version == "2.5"
    assert set(net.nodes) == {"94cc0400aa01", "94cc0400aa02"}
    assert net.nc_mac == "94cc0400aa01"
    assert net.rates[("94cc0400aa01", "94cc0400aa02")].nper == 1220
    assert net.nodes["94cc0400aa01"].local is not None


async def test_failover_to_second_adapter(hass):
    """When the primary adapter fails, the second one takes over without UpdateFailed."""
    a = FakeClient("192.0.2.10", MAC_A, fail=ClientError("dead"))
    b = FakeClient("192.0.2.11", MAC_B)

    coordinator = await _make(hass, [a, b])

    assert coordinator.last_update_success
    assert coordinator.data.link_up is True
    # The next poll tries the host that succeeded last first.
    assert coordinator._ordered_clients()[0] is b


async def test_dead_adapter_counters_are_none_not_zero(hass):
    """The key point: unavailable instead of 0.

    If the counters of a failed adapter read 0, the outage would look like a
    traffic drop in the history.
    """
    a = FakeClient("192.0.2.10", MAC_A)
    b = FakeClient("192.0.2.11", MAC_B)
    b.frame_fail = ClientError("dead")

    coordinator = await _make(hass, [a, b])

    assert coordinator.data.nodes["94cc0400aa01"].local is not None
    assert coordinator.data.nodes["94cc0400aa02"].local is None
    assert "94cc0400aa02" in coordinator.data.unreachable


async def test_all_adapters_unreachable_raises_unreachable(hass):
    """Unreachable adapters are logged once at info level, not as an error."""
    a = FakeClient("192.0.2.10", MAC_A, fail=GoCoaxError("gone"))
    coordinator = GoCoaxCoordinator(hass, _entry(hass), [a], 30)

    with pytest.raises(UpdateFailedUnreachable) as exc_info:
        await coordinator._async_update_data()
    assert exc_info.value.translation_key == "no_adapter_reachable"


async def test_unexpected_payload_is_a_plain_update_failure(hass):
    """A garbled answer is a real error, not an unreachable device."""
    a = FakeClient("192.0.2.10", MAC_A, fail=IndexError("short payload"))
    coordinator = GoCoaxCoordinator(hass, _entry(hass), [a], 30)

    with pytest.raises(UpdateFailed) as exc_info:
        await coordinator._async_update_data()
    assert not isinstance(exc_info.value, UpdateFailedUnreachable)
    assert exc_info.value.translation_key == "unexpected_payload"


async def test_auth_error_triggers_reauth(hass):
    """A 401 is not a transient error; it has to start the reauth flow."""
    a = FakeClient("192.0.2.10", MAC_A, fail=GoCoaxAuthError("401"))
    coordinator = GoCoaxCoordinator(hass, _entry(hass), [a], 30)

    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()


async def test_unreachable_peer_at_setup_does_not_block(hass):
    """A peer that is dead during setup must not prevent the integration."""
    a = FakeClient("192.0.2.10", MAC_A)
    b = FakeClient("192.0.2.11", MAC_B)
    b.fail = ClientError("dead")

    coordinator = await _make(hass, [a, b])

    assert coordinator.last_update_success
    assert "192.0.2.10" in coordinator.host_macs
