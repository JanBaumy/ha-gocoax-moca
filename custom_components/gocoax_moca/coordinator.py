"""Polling coordinator for a MoCA network.

One coordinator serves the whole config entry: registers 0x16 and 0x1D return
data for every node, so polling a single adapter covers the entire network.
Only the Ethernet counters (0x14) differ per adapter.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from aiohttp import ClientError
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
    UpdateFailedUnreachable,
)

from .api import GoCoaxAuthError, GoCoaxClient, GoCoaxError
from .api.decode import (
    FRAME_RX_BAD,
    FRAME_RX_DROPPED,
    FRAME_RX_GOOD,
    FRAME_TX_BAD,
    FRAME_TX_DROPPED,
    FRAME_TX_GOOD,
    LOCAL_LINK_STATUS,
    LOCAL_NC_ID,
    LOCAL_NET_MOCA_VER,
    LOCAL_NODE_BITMASK,
    NET_MAC_HI,
    NET_MAC_LO,
    NET_MOCA_VER,
    mac_from_words,
    moca_version,
    nodes_from_bitmask,
    normalize_mac,
    u64,
)
from .api.fmr import compute_phy_rates
from .const import DOMAIN
from .models import LocalStats, MocaNetwork, MocaNode

_LOGGER = logging.getLogger(__name__)

type GoCoaxConfigEntry = ConfigEntry[GoCoaxCoordinator]

# Errors that mean "this adapter cannot be reached right now".
_CONNECTION_ERRORS = (GoCoaxError, ClientError, TimeoutError)
# Errors that mean "the adapter answered, but not in the expected shape".
_PAYLOAD_ERRORS = (IndexError, KeyError)


class GoCoaxCoordinator(DataUpdateCoordinator[MocaNetwork]):
    """Poll the MoCA network, falling back to another adapter when needed."""

    config_entry: GoCoaxConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: GoCoaxConfigEntry,
        clients: list[GoCoaxClient],
        scan_interval: int,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name="GoCoax MoCA",
            update_interval=timedelta(seconds=scan_interval),
        )
        self._clients = clients
        # Host MAC per client; filled in _async_setup, it maps the Ethernet
        # counters to the right adapter device.
        self._host_macs: dict[str, str] = {}
        self._primary: GoCoaxClient = clients[0]
        # Device registry id of the network device; the adapter devices link to
        # it. Set by async_setup_entry before the platforms are set up.
        self.network_device_id: str | None = None

    async def _async_setup(self) -> None:
        """Read the static identity data once.

        Runs only on the first refresh, so only identity belongs here.
        Everything that has to be able to recover is fetched on every poll.
        """
        for client in self._clients:
            try:
                words = await client.async_own_mac()
            except GoCoaxAuthError as err:
                raise ConfigEntryAuthFailed(str(err)) from err
            except _CONNECTION_ERRORS as err:
                # A peer that is unreachable during setup must not block the
                # integration; it just has no counters until the next reload.
                _LOGGER.warning(
                    "Could not read the MAC address of %s during setup: %s",
                    client.host,
                    err,
                )
                continue
            self._host_macs[client.host] = normalize_mac(
                mac_from_words(words[0], words[1])
            )

    def _ordered_clients(self) -> list[GoCoaxClient]:
        """The host that succeeded last goes first."""
        return [self._primary] + [c for c in self._clients if c is not self._primary]

    async def _async_update_data(self) -> MocaNetwork:
        last_exc: Exception | None = None
        network: MocaNetwork | None = None

        for client in self._ordered_clients():
            try:
                network = await self._fetch_network(client)
            except GoCoaxAuthError as err:
                # Wrong credentials are not a transient error -> reauth.
                raise ConfigEntryAuthFailed(str(err)) from err
            except (*_CONNECTION_ERRORS, *_PAYLOAD_ERRORS) as err:
                last_exc = err
                _LOGGER.debug("Fetching network data from %s failed: %s", client.host, err)
                continue
            self._primary = client
            break

        if network is None:
            if isinstance(last_exc, _PAYLOAD_ERRORS):
                raise UpdateFailed(
                    translation_domain=DOMAIN,
                    translation_key="unexpected_payload",
                    translation_placeholders={"error": str(last_exc)},
                ) from last_exc
            # Logged once at info level instead of an error on every poll.
            raise UpdateFailedUnreachable(
                translation_domain=DOMAIN,
                translation_key="no_adapter_reachable",
                translation_placeholders={"error": str(last_exc)},
            ) from last_exc

        return await self._add_local_stats(network)

    async def _fetch_network(self, client: GoCoaxClient) -> MocaNetwork:
        """Network-wide registers; valid regardless of which adapter is asked."""
        local = await client.async_local_info()
        node_ids = nodes_from_bitmask(local[LOCAL_NODE_BITMASK])

        net_info = {n: await client.async_net_info(n) for n in node_ids}
        nc_id = local[LOCAL_NC_ID] & 0xFF
        nc_ver = net_info[nc_id][NET_MOCA_VER] & 0xFF

        fmr_raw = {}
        for node in node_ids:
            version = 1 if min(nc_ver, net_info[node][NET_MOCA_VER] & 0xFF) < 0x20 else 2
            fmr_raw[node] = await client.async_fmr(node, version)

        rates_by_id, gcd_by_id = compute_phy_rates(local, net_info, fmr_raw)

        macs = {
            node: normalize_mac(
                mac_from_words(words[NET_MAC_HI], words[NET_MAC_LO])
            )
            for node, words in net_info.items()
        }

        nodes = {
            macs[node]: MocaNode(
                mac=macs[node],
                mac_pretty=format_mac(macs[node]),
                node_id=node,
                moca_version=moca_version(words[NET_MOCA_VER] & 0xFF),
                gcd=gcd_by_id.get(node),
                is_nc=node == nc_id,
            )
            for node, words in net_info.items()
        }

        # Re-key the rates by MAC address: node IDs are not stable.
        rates = {
            (macs[src], macs[dst]): rate
            for (src, dst), rate in rates_by_id.items()
            if src in macs and dst in macs
        }

        misc = await client.async_misc_phy()
        m25 = await client.async_m25_phy()
        lof = await client.async_lof()

        return MocaNetwork(
            link_up=bool(local[LOCAL_LINK_STATUS]),
            moca_version=moca_version(local[LOCAL_NET_MOCA_VER]),
            node_mask=local[LOCAL_NODE_BITMASK],
            nc_mac=macs.get(nc_id),
            nodes=nodes,
            rates=rates,
            beacon_channel=misc[1] if len(misc) > 1 else None,
            first_channel=m25[2] if len(m25) > 2 else None,
            num_channels=m25[3] if len(m25) > 3 else None,
            lof=lof[0] if lof else None,
        )

    async def _add_local_stats(self, network: MocaNetwork) -> MocaNetwork:
        """Ethernet counters per adapter, best effort.

        A dead adapter makes its own sensors unavailable, but does not
        invalidate the whole poll: the network-wide values are still valid.
        """
        for client in self._clients:
            mac = self._host_macs.get(client.host)
            if mac is None or mac not in network.nodes:
                continue
            try:
                words = await client.async_frame_info()
            except GoCoaxAuthError as err:
                raise ConfigEntryAuthFailed(str(err)) from err
            except (*_CONNECTION_ERRORS, IndexError) as err:
                _LOGGER.debug("Could not read the counters of %s: %s", client.host, err)
                network.unreachable.add(mac)
                continue

            node = network.nodes[mac]
            network.nodes[mac] = MocaNode(
                mac=node.mac,
                mac_pretty=node.mac_pretty,
                node_id=node.node_id,
                moca_version=node.moca_version,
                gcd=node.gcd,
                is_nc=node.is_nc,
                local=LocalStats(
                    tx_good=u64(words, FRAME_TX_GOOD),
                    tx_bad=u64(words, FRAME_TX_BAD),
                    tx_dropped=u64(words, FRAME_TX_DROPPED),
                    rx_good=u64(words, FRAME_RX_GOOD),
                    rx_bad=u64(words, FRAME_RX_BAD),
                    rx_dropped=u64(words, FRAME_RX_DROPPED),
                ),
            )
        return network

    @property
    def host_macs(self) -> dict[str, str]:
        """MAC per configured host; only these provide Ethernet counters."""
        return self._host_macs
