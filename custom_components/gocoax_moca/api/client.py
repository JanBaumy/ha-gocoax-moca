"""Read-only aiohttp client for the JSON API of an MXL371x adapter.

The web UI of the adapter is a pure JavaScript shell on top of this API.
Calling convention (verified on the device):

    POST /ms/<iface>/<register>   body: {"data":[...]}   ->  {"data":["0x..", ..]}

- HTTP basic auth; without it -> 401
- CSRF: GET /devStatus.html returns Set-Cookie csrf_token. Every POST needs
  the cookie AND the X-CSRF-TOKEN header; only one of them -> 400.
- The request Content-Type must be x-www-form-urlencoded, although the body
  is JSON.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging

from aiohttp import ClientSession, ClientTimeout

from .exceptions import GoCoaxAuthError, GoCoaxCsrfError
from .registers import READ_REGISTERS

_LOGGER = logging.getLogger(__name__)

_TIMEOUT = ClientTimeout(total=10)


class GoCoaxClient:
    """Read-only access to exactly one adapter."""

    def __init__(
        self,
        session: ClientSession,
        host: str,
        username: str,
        password: str,
    ) -> None:
        self._session = session
        self.host = host
        self._base = f"http://{host}"
        # Build the header by hand instead of using aiohttp.BasicAuth: that is
        # deprecated in aiohttp 3.14, and its replacement does not exist in
        # older versions; whichever one HA ships should not matter here.
        token = base64.b64encode(f"{username}:{password}".encode()).decode()
        self._auth_header = {"Authorization": f"Basic {token}"}
        self._csrf: str | None = None
        # Serializes all requests to this host. If they ran in parallel, a
        # rotated token would trigger several concurrent refreshes that
        # invalidate each other.
        self._lock = asyncio.Lock()

    async def _refresh_token(self) -> None:
        """Fetch a fresh CSRF token.

        The token rotates as soon as someone opens the web UI in parallel, so
        this is not just a setup step but also the retry path.
        """
        async with self._session.get(
            f"{self._base}/devStatus.html",
            headers=self._auth_header,
            timeout=_TIMEOUT,
        ) as resp:
            if resp.status == 401:
                raise GoCoaxAuthError(f"{self._base}: basic auth rejected")
            resp.raise_for_status()
            # Read straight from the Set-Cookie header instead of the cookie
            # jar: the jar of async_get_clientsession is shared with every
            # integration, and aiohttp only stores cookies for bare IP hosts
            # with unsafe=True.
            for morsel in resp.cookies.values():
                if morsel.key == "csrf_token":
                    self._csrf = morsel.value
                    return
        raise GoCoaxCsrfError(f"{self._base}: no csrf_token in Set-Cookie")

    async def _post(self, key: str, data: list[int] | None = None) -> list[int]:
        """Read a register from the allowlist."""
        path = READ_REGISTERS[key]  # KeyError instead of a free-form path
        body = json.dumps({"data": data if data is not None else []})

        async with self._lock:
            if self._csrf is None:
                await self._refresh_token()

            for attempt in (1, 2):  # exactly one retry
                async with self._session.post(
                    f"{self._base}{path}",
                    data=body,
                    headers={
                        **self._auth_header,
                        "Content-Type": "application/x-www-form-urlencoded",
                        "X-CSRF-TOKEN": self._csrf or "",
                        "Cookie": f"csrf_token={self._csrf}",
                    },
                    timeout=_TIMEOUT,
                ) as resp:
                    if resp.status == 401:
                        raise GoCoaxAuthError(f"{self._base}: basic auth rejected")
                    if resp.status == 400:
                        if attempt == 1:
                            _LOGGER.debug("%s: 400, fetching a new token", path)
                            await self._refresh_token()
                            continue
                        # A second 400 despite a fresh token is no longer a CSRF
                        # problem, but a wrong argument for this register.
                        raise GoCoaxCsrfError(
                            f"{self._base}{path}: 400 even after a token refresh"
                        )
                    resp.raise_for_status()
                    payload = await resp.json()
                return [int(word, 16) for word in payload["data"]]

        raise AssertionError("unreachable")  # pragma: no cover

    # -- Named reads -----------------------------------------------------------

    async def async_local_info(self) -> list[int]:
        """0x15: own node ID, NC, link, network version, node bitmask, SoC version."""
        return await self._post("local_info")

    async def async_net_info(self, node: int) -> list[int]:
        """0x16: MAC address and MoCA version of a node (readable network-wide)."""
        return await self._post("net_info", [node])

    async def async_fmr(self, node: int, version: int) -> list[int]:
        """0x1D: raw FMR data of a node, the basis of the PHY rates."""
        return await self._post("fmr", [1 << node, version])

    async def async_frame_info(self) -> list[int]:
        """0x14: Ethernet counters, of this adapter itself only."""
        return await self._post("frame_info", [0])

    async def async_misc_phy(self) -> list[int]:
        """0x24: beacon channel."""
        return await self._post("misc_phy")

    async def async_m25_phy(self) -> list[int]:
        """0x7f: first channel, number of channels."""
        return await self._post("m25_phy")

    async def async_lof(self) -> list[int]:
        return await self._post("lof")

    async def async_own_mac(self) -> list[int]:
        """0x103: MAC address of the device asked (regardless of the argument)."""
        return await self._post("own_mac", [0])

    async def async_own_ip(self) -> list[int]:
        return await self._post("own_ip")

    async def async_chip_id(self) -> list[int]:
        return await self._post("chip_id", [0])
