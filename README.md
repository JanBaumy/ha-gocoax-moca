# GoCoax MoCA for Home Assistant

![GoCoax MoCA: MoCA network monitoring for Home Assistant](https://raw.githubusercontent.com/JanBaumy/ha-gocoax-moca/main/images/banner.png)

[![HACS][hacs-badge]][hacs-url]
[![License][license-badge]](LICENSE)
[![CI][ci-badge]][ci-url]

Monitors GoCoax / MaxLinear MoCA adapters (MXL371x) through the JSON API behind
their web interface.

No web scraping: the PHY rates are not in the HTML at all, because the web UI
computes them in the browser from raw FMR data. This integration does that
calculation itself, which also makes values available that a scraper never
sees, above all the **GCD rate** and the **error counters**.

## Supported hardware

- **GoCoax MoCA 2.5 adapters** based on the MaxLinear MXL371x chipset; this is
  the hardware the integration was developed and tested with.
- **Kiwee Broadband MoCA 2.5 adapters with PoE**, both the single 2.5GbE
  802.3af/at and the dual 2.5GbE 802.3bt models, are
  [reported to work](https://github.com/JanBaumy/ha-gocoax-moca/issues/1) by
  the community.

Other adapters with the same chipset and web interface may work too. If yours
does, or does not, please [open an issue][issues].

## Requirements

- Home Assistant **2026.12** or newer
- At least one reachable adapter with its web interface enabled

<!-- ha-marketplace:exclude-start -->
## Installation

### Through the Marketplace / HACS (recommended)

[![Open your Home Assistant instance and open this repository.][my-repo-badge]][my-repo-url]

The button opens this repository in the Marketplace of your own Home
Assistant, or in HACS if you use that, and offers to add it as a custom
repository. Then click **Download**. Without the button, add
`https://github.com/JanBaumy/ha-gocoax-moca` as a custom repository of type
**Integration**.

Updates then show up under **Settings → Updates**, like those of any other
integration.

### Manually

Copy `custom_components/gocoax_moca/` into the `custom_components/` folder of
your Home Assistant configuration, so that `configuration.yaml` and
`custom_components/gocoax_moca/manifest.json` sit in the same config folder.
Then restart Home Assistant.
<!-- ha-marketplace:exclude-end -->

## Setup

[![Open your Home Assistant instance and start setting up GoCoax MoCA.][my-setup-badge]][my-setup-url]

Go to **Settings → Devices & services → Add integration** and search for
**GoCoax MoCA**. Enter the host or IP address of one adapter together with its
credentials; the defaults `admin` / `gocoax` are pre-filled.

Adding **one** adapter is enough: registers `0x16` and `0x1D` return data for
every node of the MoCA network, so a single poll covers all of them.

A second step then lists the other nodes that were discovered and lets you enter
their IP addresses. Doing so adds their Ethernet counters and lets the
integration fall back to them if the first adapter becomes unreachable. Leaving
a field empty is fine: the node is still created, it just has no Ethernet
counters.

MoCA only carries MAC addresses, never IPs, which is why Home Assistant cannot
discover those addresses on its own. You can add them later at any time with
**Configure** on the integration, which is also where the polling interval
lives (10–300 s, default 30 s).

## Entities

**Network device:** link, active nodes, network MoCA version, network
coordinator, beacon channel, channels, LOF.

**Per adapter:** online, GCD rate, MoCA version, node ID, directional PHY rates
to every peer, and the Ethernet counters (Tx/Rx good, bad, dropped). The
counters are only available for adapters whose IP address is known.

Enabled by default are the values that carry a warning signal: **GCD rate**,
**PHY rates** and the **error counters** (`bad`, `dropped`). A PHY rate that
drops in one direction only, or a falling GCD rate, points at a cable or
splitter problem well before throughput suffers noticeably.

VLPER rates and the `good` counters ship as diagnostic entities but are
disabled: on a healthy MoCA 2.5 network they read 0, and a sensor that is always
zero looks like a defect.

Devices and entities are identified by MAC address, never by MoCA node ID: node
IDs are not stable across reboots, and the network coordinator role moves
between adapters.

## Safety

The integration only ever **reads**. The permitted registers live in a frozen
allowlist (`api/registers.py`), and the client exposes no free-form path. Write
access and the reboot call sit in the same address space on the device, so this
is enforced structurally rather than by convention.

## Troubleshooting

- **Diagnostics:** the integration's ⋮ menu offers **Download diagnostics**,
  with the decoded registers of the whole network and the credentials redacted.
  Attach it to a bug report.
- **Debug logging:** add this to `configuration.yaml` and restart:

  ```yaml
  logger:
    logs:
      custom_components.gocoax_moca: debug
  ```

## Development

```bash
uv python install 3.14.2      # required by Home Assistant 2026.12
uv sync
uv run pytest -q
uvx ruff check .
uv run python scripts/dump_registers.py <ip> --decode   # against real hardware
```

Tests run against Home Assistant 2026.12.1 with the `pytest-homeassistant`
package. Home Assistant itself only runs on Linux and macOS, so on Windows run
the tests in WSL; CI runs them on Linux.

`scripts/dump_registers.py` also records the test fixtures: without `--decode`
it writes the raw registers as JSON. Regenerate fixtures with it, not by hand.

Contributions are welcome. Please keep comments, docstrings and commit messages
in English, and put user-facing strings in `strings.json` and `translations/`.

## License

MIT; see [LICENSE](LICENSE). The integration is a community project and is not
affiliated with GoCoax, MaxLinear or Kiwee Broadband.

[hacs-badge]: https://img.shields.io/badge/HACS-Custom-41BDF5.svg
[hacs-url]: https://hacs.xyz/
[license-badge]: https://img.shields.io/badge/license-MIT-blue.svg
[ci-badge]: https://github.com/JanBaumy/ha-gocoax-moca/actions/workflows/ci.yml/badge.svg
[ci-url]: https://github.com/JanBaumy/ha-gocoax-moca/actions/workflows/ci.yml
[issues]: https://github.com/JanBaumy/ha-gocoax-moca/issues
[my-repo-badge]: https://my.home-assistant.io/badges/hacs_repository.svg
[my-repo-url]: https://my.home-assistant.io/redirect/hacs_repository/?owner=JanBaumy&repository=ha-gocoax-moca&category=integration
[my-setup-badge]: https://my.home-assistant.io/badges/config_flow_start.svg
[my-setup-url]: https://my.home-assistant.io/redirect/config_flow_start/?domain=gocoax_moca
