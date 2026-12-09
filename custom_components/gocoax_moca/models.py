"""Data model of a MoCA network, as the coordinator provides it."""

from __future__ import annotations

from dataclasses import dataclass, field

from .api.fmr import PhyRate


@dataclass(frozen=True, slots=True)
class LocalStats:
    """Ethernet counters of one adapter.

    Only readable from the adapter itself (register 0x14). If it cannot be
    reached, the field is None and the sensors become unavailable.
    """

    tx_good: int
    tx_bad: int
    tx_dropped: int
    rx_good: int
    rx_bad: int
    rx_dropped: int


@dataclass(frozen=True, slots=True)
class MocaNode:
    """A node in the MoCA network, identified by its MAC address."""

    mac: str  # normalized, without separators
    mac_pretty: str  # 94:cc:04:00:aa:01
    node_id: int  # not stable; for display only
    moca_version: str
    gcd: int | None
    is_nc: bool
    local: LocalStats | None = None


@dataclass(frozen=True, slots=True)
class MocaNetwork:
    """State of the whole network, as seen by one poll."""

    link_up: bool
    moca_version: str
    node_mask: int
    nc_mac: str | None
    nodes: dict[str, MocaNode]  # key: normalized MAC
    rates: dict[tuple[str, str], PhyRate]  # (from_mac, to_mac)
    beacon_channel: int | None = None
    first_channel: int | None = None
    num_channels: int | None = None
    lof: int | None = None
    # Hosts that could not be reached in this poll (normalized MACs).
    unreachable: set[str] = field(default_factory=set)

    @property
    def node_count(self) -> int:
        return len(self.nodes)
