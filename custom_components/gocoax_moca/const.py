"""Constants of the integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "gocoax_moca"

CONF_PEERS: Final = "peers"  # {mac: host} for adapters with a known IP

DEFAULT_USERNAME: Final = "admin"
DEFAULT_PASSWORD: Final = "gocoax"
DEFAULT_SCAN_INTERVAL: Final = 30
MIN_SCAN_INTERVAL: Final = 10
MAX_SCAN_INTERVAL: Final = 300

CONF_SCAN_INTERVAL: Final = "scan_interval"

# Chip ID 0x16 = MXL371x. Other values are no reason to abort, but worth a
# warning: the field indices are only verified for this family.
CHIP_ID_MXL371X: Final = 0x16
