"""Allowed read registers of the MXL371x JSON API.

Frozen on purpose: PUT write access and the reboot call (/ms/1/0xb00,
/ms/1/0xb01) live in the same address space. The client knows no free-form
path, only the keys of this table, so no later change can write by accident.

Every entry was verified on the device and is taken from the web UI.
"""

from __future__ import annotations

from types import MappingProxyType

READ_REGISTERS = MappingProxyType(
    {
        "local_info": "/ms/0/0x15",  # node ID, NC, link, network version, bitmask, SoC
        "net_info": "/ms/0/0x16",  # per node: MAC, MoCA version
        "fmr": "/ms/0/0x1D",  # raw FMR data -> PHY rates
        "frame_info": "/ms/0/0x14",  # Ethernet counters (local only)
        "misc_phy": "/ms/0/0x24",  # beacon channel
        "m25_phy": "/ms/0/0x7f",  # first channel, number of channels
        "lof": "/ms/0/0x1003/GET",
        "own_mac": "/ms/1/0x103/GET",
        "own_ip": "/ms/1/0x20b/GET",
        "chip_id": "/ms/1/0x303/GET",
    }
)
