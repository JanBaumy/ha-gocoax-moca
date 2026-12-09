"""Tests of the PHY rate calculation."""

from __future__ import annotations

from api.fmr import compute_phy_rates


def test_live_rates_match_reference(live_2nodes):
    """Regression against the recorded raw data of 192.0.2.10.

    The exact values belong to this recording; between two polls the rates
    vary by a few Mbit/s. The order of magnitude is also checked against the
    independently verified reference (~1200 off the diagonal, ~600 on it),
    where an offset error shows up at once.
    """
    rates, gcd = compute_phy_rates(
        live_2nodes["local_info"], live_2nodes["net_info"], live_2nodes["fmr"]
    )

    assert rates[(0, 1)].nper == 1220
    assert rates[(1, 0)].nper == 1183
    assert gcd[0] == 597
    assert gcd[1] == 578

    assert 1100 < rates[(0, 1)].nper < 1300
    assert 500 < gcd[0] < 700

    # VLPER is 0 off the diagonal, and set on it.
    assert rates[(0, 1)].vlper == 0
    assert rates[(1, 0)].vlper == 0
    assert rates[(0, 0)].vlper > 0


def test_absent_slot_shifts_read_index(synth_gap):
    """The actual purpose of this test module.

    Bitmask 0b1101: slot 1 is empty and shifts read_idx by two words. An
    implementation that iterates only over the active nodes reads the filler
    word deliberately set to 0xdeadbeef at slot 2, and visibly fails here. The
    live fixture cannot catch this: nodes 0 and 1 have no gap there, and both
    variants give the same result.

    Expected values derived by hand from phyRates.html:
      j=0: w[10] -> gap 26, ofdmb 3924 -> 569 Mbit/s (VLPER: gap 26, 3840 -> 557)
      j=1: absent, align=False, ver>=0x20 -> read_idx += 2
      j=2: w[13] -> gap 16, ofdmb 8149 -> 1224 Mbit/s
      j=3: w[14] lo + w[15] -> gap 26, ofdmb 3973 -> 576 Mbit/s
    """
    rates, gcd = compute_phy_rates(
        synth_gap["local_info"], synth_gap["net_info"], synth_gap["fmr"]
    )

    assert rates[(0, 0)].nper == 569
    assert rates[(0, 0)].vlper == 557
    assert rates[(0, 2)].nper == 1224
    assert rates[(0, 3)].nper == 576

    # Slot 1 is empty, so there must be no rate to it.
    assert (0, 1) not in rates

    # The GCD rate is on the diagonal, i.e. at j == node ID.
    assert gcd[0] == 569
    assert gcd[2] == 1224
    assert gcd[3] == 576


def test_moca1_node_has_no_gcd(synth_gap):
    """1.x nodes lack the mixed-mode branch -> None rather than a number."""
    synth_gap["net_info"][2][4] = 0x11  # set node 2 to MoCA 1.1
    _, gcd = compute_phy_rates(
        synth_gap["local_info"], synth_gap["net_info"], synth_gap["fmr"]
    )
    assert gcd[2] is None
