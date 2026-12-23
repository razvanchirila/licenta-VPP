from datetime import date

import numpy as np
import pytest
from conftest import const, make_scenario

from vpp_core.controllers import RuleBasedController
from vpp_core.dispatch import FLOWS
from vpp_core.experiments import baseline_controllers
from vpp_core.metrics import compute_metrics
from vpp_core.params import CommunityParams, HouseParams, default_community, deye_se_f16
from vpp_core.scenario import generate_scenario
from vpp_core.simulator import SimResult, simulate


def test_hand_computed_example():
    """1 house, no battery: 3 kW PV, 1 kW load for 24 h -> 2 kW exported."""
    c = CommunityParams(houses=(HouseParams(id=1),))
    sc = make_scenario(const(1, 24, 3.0), const(1, 24, 1.0), price_export=[0.3] * 24)
    m = compute_metrics(simulate(c, sc, RuleBasedController(apply_alpha=False)))
    com, h = m["community"], m["houses"][0]
    assert com["export_kwh"] == pytest.approx(48.0)
    assert com["cost_lei"] == pytest.approx(-48.0 * 0.3)
    assert com["scr"] == pytest.approx(1 / 3)
    assert com["ssr"] == pytest.approx(1.0)
    assert h["cost_lei"] == pytest.approx(com["cost_lei"])


def test_p2p_payments_cancel_at_community_level():
    c = CommunityParams(houses=(HouseParams(id=1), HouseParams(id=2)))
    sc = make_scenario([[6.0] * 24, [0.0] * 24], const(2, 24, 2.0))
    m = compute_metrics(simulate(c, sc, RuleBasedController(apply_alpha=False)))
    assert sum(h["cost_lei"] for h in m["houses"]) == pytest.approx(m["community"]["cost_lei"])
    assert m["houses"][1]["ssr"] == pytest.approx(0.0)      # everything bought (from neighbour)
    assert m["community"]["ssr"] == pytest.approx(1.0)      # nothing from the grid


@pytest.mark.parametrize("start", [date(2025, 1, 10), date(2025, 4, 10), date(2025, 6, 1)])
@pytest.mark.parametrize("seed", [0, 1, 2])
def test_energy_balance_closes_for_all_baselines(start, seed):
    c = default_community()
    sc = generate_scenario(c, start=start, n_days=3, seed=seed)
    for ctl in baseline_controllers():
        m = compute_metrics(simulate(c, sc, ctl))["community"]
        assert m["balance_error_kwh"] == pytest.approx(0.0, abs=1e-6), ctl.name


@pytest.mark.parametrize("start", [date(2025, 1, 10), date(2025, 6, 1)])
def test_battery_improves_self_sufficiency(start):
    c = default_community()
    sc = generate_scenario(c, start=start, n_days=7, seed=5)
    no_batt, local = baseline_controllers()[:2]
    m0 = compute_metrics(simulate(c, sc, no_batt))["community"]
    m1 = compute_metrics(simulate(c, sc, local))["community"]
    assert m1["ssr"] > m0["ssr"]
    assert m1["import_kwh"] < m0["import_kwh"]


def _week_with(flows: dict, soc: list[float], pv: list[float], load: list[float]):
    """One house with a 16 kWh module, hourly steps, flows and SOC given by hand."""
    n = len(pv)
    community = CommunityParams(houses=(HouseParams(id=1, battery=deye_se_f16(1)),))
    zero = np.zeros((1, n))
    sc = make_scenario([pv], [load], price_import=[1.0] * n, price_export=[0.4] * n)
    all_flows = {name: np.array([flows[name]]) if name in flows else zero for name in FLOWS}
    return SimResult(controller="x", community=community, scenario=sc, flows=all_flows,
                     soc_kwh=np.array([soc]), losses_kwh=zero)


def test_grid_energy_sold_from_the_battery_is_not_lost_pv():
    """4 kWh of PV used at home; at night the battery buys from the grid and sells to it."""
    b = deye_se_f16(1)
    pv, load = [0.0, 2.0, 2.0, 0.0], [0.0, 2.0, 2.0, 0.0]
    flows = {"imp": [5.0, 0, 0, 0], "ch": [5.0, 0, 0, 0], "exp": [0, 0, 0, 4.0], "dis": [0, 0, 0, 4.0]}
    soc = [b.soc_min_kwh, b.soc_min_kwh + 5 * b.eta_ch]
    m = compute_metrics(_week_with(flows, [*soc, soc[1], soc[1], soc[1] - 4 / b.eta_dis], pv, load))
    for part in (m["community"], m["houses"][0]):
        assert part["scr"] == pytest.approx(1.0) and part["ssr"] == pytest.approx(1.0)


def test_soc_change_is_priced():
    b = deye_se_f16(1)
    n, start = 2, b.soc_min_kwh + 5
    low = compute_metrics(_week_with({}, [start, start, start - 4], [0.0] * n, [0.0] * n))["community"]
    high = compute_metrics(_week_with({}, [start, start, start + 4], [0.0] * n, [0.0] * n))["community"]
    assert low["cost_adjusted_lei"] - low["cost_lei"] == pytest.approx(4 / b.eta_ch * 1.0)
    assert high["cost_adjusted_lei"] - high["cost_lei"] == pytest.approx(-4 * b.eta_dis * 0.4)
