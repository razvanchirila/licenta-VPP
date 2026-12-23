"""Evaluation metrics from a SimResult: energies in kWh, costs in lei, SCR / SSR as ratios.

cost_lei is the bill; cost_adjusted_lei also prices the energy the batteries end with above or below the start,
otherwise a strategy that empties them looks cheaper than one that gives them back full.
SCR and SSR follow the PV energy through the batteries and over P2P (pv_flows): energy bought from the grid and
sold later is not PV lost to export, nor load left to the grid.
    SCR = (PV - curtailed - PV exported) / PV        SSR = load supplied by PV / load served
For a house the other houses count like the grid."""
from __future__ import annotations

import numpy as np

from vpp_core.params import HouseParams
from vpp_core.scenario import Scenario
from vpp_core.simulator import SimResult


def _ratio(numerator: float, denominator: float) -> float:
    return float(numerator / denominator) if denominator > 1e-12 else 0.0


def pv_flows(result: SimResult, shared: bool) -> dict[str, np.ndarray]:
    """Energy of PV origin, kWh per house: 'load' (served), 'exp', 'p2p_out'. In each step everything that leaves
    a house or a battery has the mix of what entered it. The energy stored at the start is of no known origin and
    is not counted. shared=False: what comes from the neighbours is not PV (a house's own PV only)."""
    scenario, f = result.scenario, result.flows
    batteries = [house.battery for house in result.community.houses]
    eta_ch = np.array([b.eta_ch if b else 1.0 for b in batteries])
    eta_dis = np.array([b.eta_dis if b else 1.0 for b in batteries])
    stored = np.zeros(len(batteries))                          # PV part of the SOC
    out = {name: np.zeros(len(batteries)) for name in ("load", "exp", "p2p_out")}
    for t in range(scenario.n_steps):
        ch, dis, soc = f["ch"][:, t], f["dis"][:, t], result.soc_kwh[:, t]
        share = np.divide(stored, soc, out=np.zeros_like(soc), where=soc > 1e-9)
        pv = scenario.pv_kw[:, t] - f["curtail"][:, t] + dis * share
        total = scenario.pv_kw[:, t] - f["curtail"][:, t] + dis + f["imp"][:, t]
        sent, received = f["p2p_out"][:, t], f["p2p_in"][:, t]
        if shared and sent.sum() > 1e-9:
            mix = np.divide(pv, total, out=np.zeros_like(pv), where=total > 1e-9)
            pv = pv + received * (sent * mix).sum() / sent.sum()
        total = total + received
        mix = np.clip(np.divide(pv, total, out=np.zeros_like(pv), where=total > 1e-9), 0, 1)
        out["load"] += (scenario.load_kw[:, t] - f["shed"][:, t]) * mix * scenario.dt_h
        out["exp"] += f["exp"][:, t] * mix * scenario.dt_h
        out["p2p_out"] += sent * mix * scenario.dt_h
        stored = np.clip(stored + (eta_ch * ch * mix - dis / eta_dis * share) * scenario.dt_h, 0, None)
    return out


def soc_value_lei(result: SimResult) -> np.ndarray:
    """(n_houses,) what the SOC change over the run is worth: a deficit is bought back at the median import price,
    a surplus sold at the median export price, both through the battery's efficiency."""
    values = np.zeros(result.community.n_houses)
    for i, house in enumerate(result.community.houses):
        if house.battery is None:
            continue
        delta = result.soc_kwh[i, -1] - result.soc_kwh[i, 0]
        values[i] = (delta * house.battery.eta_dis * np.median(result.scenario.price_export) if delta > 0
                     else delta / house.battery.eta_ch * np.median(result.scenario.price_import))
    return values


def _house_metrics(
    house: HouseParams, i: int, energy: dict[str, np.ndarray], scenario: Scenario,
    pv_kwh: np.ndarray, demand_kwh: np.ndarray, served_kwh: np.ndarray, result: SimResult,
    pv_part: dict[str, np.ndarray], soc_value: float,
) -> dict:
    """`energy` holds the flows in kWh, (n_houses, n_steps)."""
    pv_total = pv_kwh[i].sum()
    used_locally = pv_total - energy["curtail"][i].sum() - pv_part["exp"][i] - pv_part["p2p_out"][i]
    bill = (
        (energy["imp"][i] * scenario.price_import).sum()
        - (energy["exp"][i] * scenario.price_export).sum()
        + (energy["p2p_in"][i] * scenario.price_p2p).sum()
        - (energy["p2p_out"][i] * scenario.price_p2p).sum()
    )
    cycles = _ratio(energy["dis"][i].sum(), house.battery.usable_kwh) if house.battery else 0.0
    return {
        "id": house.id,
        "pv_kwh": pv_total,
        "demand_kwh": demand_kwh[i].sum(),
        "shed_kwh": energy["shed"][i].sum(),
        "import_kwh": energy["imp"][i].sum(),
        "export_kwh": energy["exp"][i].sum(),
        "p2p_in_kwh": energy["p2p_in"][i].sum(),
        "p2p_out_kwh": energy["p2p_out"][i].sum(),
        "curtail_kwh": energy["curtail"][i].sum(),
        "battery_loss_kwh": result.losses_kwh[i].sum(),
        "soc_delta_kwh": result.soc_kwh[i, -1] - result.soc_kwh[i, 0],
        "cycles": cycles,
        "cost_lei": bill,
        "cost_adjusted_lei": bill - soc_value,
        "scr": _ratio(used_locally, pv_total),
        "ssr": _ratio(pv_part["load"][i], served_kwh[i].sum()),
    }


def _community_metrics(
    result: SimResult, energy: dict[str, np.ndarray], pv_kwh: np.ndarray,
    demand_kwh: np.ndarray, served_kwh: np.ndarray, pv_part: dict[str, np.ndarray], soc_value: float,
) -> dict:
    # Energy balance: PV_used + import = served + export + battery losses + delta SOC
    scenario = result.scenario

    def total(name: str) -> float:
        return float(energy[name].sum())

    pv_total, served_total = float(pv_kwh.sum()), float(served_kwh.sum())
    losses_total = float(result.losses_kwh.sum())
    soc_delta_total = float((result.soc_kwh[:, -1] - result.soc_kwh[:, 0]).sum())
    balance_error = (
        pv_total - total("curtail") + total("imp")
        - served_total - total("exp") - losses_total - soc_delta_total
    )
    bill = float((energy["imp"] * scenario.price_import).sum() - (energy["exp"] * scenario.price_export).sum())
    return {
        "controller": result.controller,
        "days": scenario.n_steps / scenario.steps_per_day,
        "pv_kwh": pv_total,
        "demand_kwh": float(demand_kwh.sum()),
        "shed_kwh": total("shed"),
        "import_kwh": total("imp"),
        "export_kwh": total("exp"),
        "p2p_kwh": total("p2p_out"),
        "curtail_kwh": total("curtail"),
        "battery_loss_kwh": losses_total,
        "soc_delta_kwh": soc_delta_total,
        "discharge_kwh": total("dis"),
        "cost_lei": bill,
        "cost_adjusted_lei": bill - soc_value,
        "peak_import_kw": float(result.flows["imp"].sum(axis=0).max()),
        "peak_export_kw": float(result.flows["exp"].sum(axis=0).max()),
        "scr": _ratio(pv_total - total("curtail") - float(pv_part["exp"].sum()), pv_total),
        "ssr": _ratio(float(pv_part["load"].sum()), served_total),
        "balance_error_kwh": balance_error,
    }


def compute_metrics(result: SimResult) -> dict:
    """{"community": {...}, "houses": [{...} per house]}."""
    scenario, dt_h = result.scenario, result.scenario.dt_h
    energy = {name: kw * dt_h for name, kw in result.flows.items()}   # kWh per step, (n_houses, n_steps)
    pv_kwh = scenario.pv_kw * dt_h
    demand_kwh = scenario.load_kw * dt_h
    served_kwh = demand_kwh - energy["shed"]

    own, shared, soc_value = pv_flows(result, shared=False), pv_flows(result, shared=True), soc_value_lei(result)
    houses = [
        _house_metrics(house, i, energy, scenario, pv_kwh, demand_kwh, served_kwh, result, own, soc_value[i])
        for i, house in enumerate(result.community.houses)
    ]
    community = _community_metrics(result, energy, pv_kwh, demand_kwh, served_kwh, shared, float(soc_value.sum()))
    return {"community": community, "houses": houses}
