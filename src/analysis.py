"""Run the SQL query library, export result tables, draw charts, write findings.

Chart colour rules (validated with the dataviz palette checker):
  * single-series charts use one hue (blue); the story is carried by ordering
  * the cause chart uses four categorical slots in fixed order
  * the heat-map is a one-hue sequential ramp
"""
from __future__ import annotations

import sqlite3

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap

from config import DB_PATH, FIG_DIR, REPORT_DIR, SQL_DIR, TABLE_DIR
from src.utils import load_named_queries

BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
INK, INK2, GRID, BASE = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
SEQ = LinearSegmentedColormap.from_list("seq_blue", ["#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"])

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "text.color": INK,
    "axes.edgecolor": BASE, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": False,
    "figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white",
})


def _style(ax, grid_axis="x"):
    ax.grid(axis=grid_axis, color=GRID, linewidth=1)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(BASE)


def _title(ax, title, subtitle=None):
    ax.set_title(title, loc="left", fontsize=13, fontweight="bold", color=INK, pad=30 if subtitle else 10)
    if subtitle:
        ax.text(0, 1.015, subtitle, transform=ax.transAxes, fontsize=9.5, color=INK2, va="bottom")


def _save(fig, name):
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG_DIR / f"{name}.png", dpi=160, bbox_inches="tight")
    plt.close(fig)


def hbar(df, label, value, name, title, subtitle, fmt="{:.1f}%", avg=None, xlim=None):
    d = df.iloc[::-1]
    fig, ax = plt.subplots(figsize=(8.2, 0.42 * len(d) + 1.6))
    ax.barh(d[label], d[value], height=0.62, color=BLUE)
    _style(ax, "x")
    ax.spines["left"].set_visible(False)
    top = d[value].max()
    for y, v in enumerate(d[value]):
        ax.text(v + top * 0.012, y, fmt.format(v), va="center", fontsize=9, color=INK)
    if avg is not None:
        ax.axvline(avg, color=INK2, linewidth=1.2)
        ax.text(avg, len(d) - 0.35, f" network {avg:.1f}%", fontsize=8.5, color=INK2, va="bottom")
    ax.set_xlim(*(xlim or (0, top * 1.14)))
    _title(ax, title, subtitle)
    _save(fig, name)


def make_charts(R: dict[str, pd.DataFrame]) -> None:
    kpi = R["q01_overall_kpis"].iloc[0]
    net = float(kpi.delay_rate_pct)

    # 1. airlines
    a = R["q02_airline_ranking"].copy()
    a["label"] = a["airline_name"]
    hbar(a, "label", "delay_rate_pct", "01_airline_delay_rate", "Budget carriers run the most late arrivals",
         "Share of completed flights arriving 15+ minutes late, by airline", avg=net)

    # 2. airports
    p = R["q03_origin_airport_delays"].head(12).copy()
    p["label"] = p["airport_code"] + "  " + p["city"]
    hbar(p, "label", "dep_delay_rate_pct", "02_airport_delay_rate", "Northeast and Chicago airports lead on departure delays",
         "Share of departures leaving 15+ minutes late — 12 worst of 25 airports")

    # 3. routes
    r = R["q05_worst_routes_by_rate"].head(12).copy()
    hbar(r, "route", "delay_rate_pct", "03_route_delay_rate", "Northeast-corridor and Chicago routes top the delay list",
         "Delay rate on routes with 150+ flights — 12 worst", avg=net)

    # 4. hour of day
    h = R["q06_delays_by_hour"]
    fig, ax = plt.subplots(figsize=(8.2, 4.2))
    ax.plot(h.dep_hour, h.delay_rate_pct, color=BLUE, linewidth=2, solid_capstyle="round")
    pk = h.loc[h.delay_rate_pct.idxmax()]
    lo = h.loc[h.delay_rate_pct.idxmin()]
    for pt, dy, ha, dx in ((pk, 1.2, "center", 0.0), (lo, -2.2, "left", -0.3)):
        ax.scatter(pt.dep_hour, pt.delay_rate_pct, s=64, color=BLUE, edgecolor="white", linewidth=2, zorder=3)
        ax.text(pt.dep_hour + dx, pt.delay_rate_pct + dy, f"{pt.delay_rate_pct:.1f}%  ({int(pt.dep_hour):02d}:00)", ha=ha, fontsize=9)
    _style(ax, "y")
    ax.set_xticks(range(5, 24, 2)); ax.set_xticklabels([f"{x:02d}:00" for x in range(5, 24, 2)])
    ax.set_ylim(10, max(h.delay_rate_pct) + 5); ax.set_ylabel("% of flights 15+ min late")
    ax.set_xlabel("Scheduled departure hour")
    _title(ax, "Delays build through the day", "Arrival delay rate by scheduled departure hour")
    _save(fig, "04_delay_by_hour")

    # 5. month / season
    m = R["q07_delays_by_month"]
    fig, ax = plt.subplots(figsize=(8.2, 4.2))
    ax.plot(m.month_name.str[:3], m.delay_rate_pct, color=BLUE, linewidth=2, marker="o", markersize=7,
            markeredgecolor="white", markeredgewidth=2)
    pk = m.loc[m.delay_rate_pct.idxmax()]
    ax.text(pk.month_name[:3], pk.delay_rate_pct + 0.8, f"{pk.delay_rate_pct:.1f}%", ha="center", fontsize=9)
    ax.axhline(net, color=INK2, linewidth=1)
    ax.text(11.1, net, f"network {net:.1f}%", fontsize=8.5, color=INK2, va="center")
    _style(ax, "y")
    ax.set_ylim(max(0, m.delay_rate_pct.min() - 6), m.delay_rate_pct.max() + 4)
    ax.set_ylabel("% of flights 15+ min late")
    _title(ax, "Summer and winter peaks", "Arrival delay rate by month")
    _save(fig, "05_delay_by_month")

    # 6. causes (minutes) - four categorical slots, fixed order; security (<0.1%) omitted
    c = R["q09_delay_causes"]
    c = c[c.cause != "Security"].sort_values("delay_minutes", ascending=False).reset_index(drop=True)
    colors = {"Late Aircraft": BLUE, "Carrier": ORANGE, "NAS / Air Traffic": AQUA, "Weather": YELLOW}
    fig, ax = plt.subplots(figsize=(8.2, 3.0))
    left = 0.0
    tot = c.delay_minutes.sum()
    for _, row in c.iterrows():
        w = row.delay_minutes / tot * 100
        ax.barh(0, w - 0.25, left=left, height=0.5, color=colors[row.cause], label=row.cause)
        ax.text(left + w / 2, 0, f"{row.pct_of_delay_minutes:.0f}%", ha="center", va="center", fontsize=10,
                color="#0b0b0b" if row.cause in ("Weather", "NAS / Air Traffic") else "white", fontweight="bold")
        left += w
    ax.set_xlim(0, 100); ax.set_ylim(-0.6, 0.6); ax.axis("off")
    ax.legend(ncol=4, loc="lower left", bbox_to_anchor=(0, -0.22), frameon=False, fontsize=9, handlelength=1, handleheight=1)
    ax.set_title("Late-arriving aircraft cause the most delay minutes", loc="left", fontsize=13, fontweight="bold", pad=24)
    ax.text(0, 1.02, "Share of total attributed delay minutes (security delays <0.1%, not shown)", transform=ax.transAxes,
            fontsize=9.5, color=INK2)
    _save(fig, "06_delay_causes")

    # 7. cause mix by airline (100% stacked, ordered by carrier share)
    cm = R["q11_causes_by_airline"].sort_values("carrier_pct")
    fig, ax = plt.subplots(figsize=(8.2, 0.42 * len(cm) + 1.9))
    left = np.zeros(len(cm))
    for col, lab, colr in (("late_aircraft_pct", "Late Aircraft", BLUE), ("carrier_pct", "Carrier", ORANGE),
                           ("nas_pct", "NAS / Air Traffic", AQUA), ("weather_pct", "Weather", YELLOW)):
        ax.barh(cm.airline_name, cm[col] - 0.3, left=left, height=0.62, color=colr, label=lab)
        left += cm[col].to_numpy()
    ax.set_xlim(0, 100); ax.set_xlabel("% of airline's delay minutes")
    ax.spines["left"].set_visible(False); ax.tick_params(length=0)
    ax.legend(ncol=4, loc="lower left", bbox_to_anchor=(0, 1.0), frameon=False, fontsize=9, handlelength=1, handleheight=1)
    fig.subplots_adjust(top=0.84)
    _save(fig, "07_causes_by_airline")

    # 8. airport x month heat-map
    hm = R["q18_airport_by_month"].pivot(index="airport_code", columns="month", values="dep_delay_rate_pct")
    order = R["q03_origin_airport_delays"]["airport_code"].tolist()
    hm = hm.loc[order]
    fig, ax = plt.subplots(figsize=(8.6, 8.0))
    im = ax.imshow(hm.to_numpy(), aspect="auto", cmap=SEQ)
    ax.set_xticks(range(12)); ax.set_xticklabels(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])
    ax.set_yticks(range(len(hm))); ax.set_yticklabels(hm.index)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    vmax = np.nanmax(hm.to_numpy())
    for i in range(hm.shape[0]):
        for j in range(hm.shape[1]):
            v = hm.iat[i, j]
            ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=7.5, color="white" if v > vmax * 0.62 else INK)
    cb = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02); cb.outline.set_visible(False); cb.ax.tick_params(length=0)
    _title(ax, "Where and when departures run late", "Departure delay rate (%) by origin airport and month — airports ordered worst to best")
    _save(fig, "08_airport_month_heatmap")

    # 9. cancellation reasons
    cr = R["q13_cancellation_reasons"].copy()
    hbar(cr, "reason", "pct_of_cancellations", "09_cancellation_reasons", "Why flights are cancelled",
         "Share of cancelled flights by recorded reason", fmt="{:.0f}%")


def build_findings(R: dict[str, pd.DataFrame]) -> str:
    k = R["q01_overall_kpis"].iloc[0]
    al = R["q02_airline_ranking"]
    ap = R["q03_origin_airport_delays"]
    rt = R["q05_worst_routes_by_rate"]
    hr = R["q06_delays_by_hour"]
    mo = R["q07_delays_by_month"]
    se = R["q07b_delays_by_season"]
    ca = R["q09_delay_causes"]
    cc = R["q10_primary_cause_of_delayed_flights"]
    cn = R["q13_cancellation_reasons"]
    ty = R["q02b_airline_type"]
    dist = R["q19_distance_bands"]
    wd = R["q16_worst_days"]
    hot = R["q20_airline_airport_hotspots"]
    ca_m = ca.set_index("cause")

    def air(i):
        r = al.iloc[i]; return f"{r.airline_name} ({r.delay_rate_pct:.1f}%)"

    best, worst = hr.loc[hr.delay_rate_pct.idxmin()], hr.loc[hr.delay_rate_pct.idxmax()]
    mbest, mworst = mo.loc[mo.delay_rate_pct.idxmin()], mo.loc[mo.delay_rate_pct.idxmax()]
    sworst = se.loc[se.delay_rate_pct.idxmax()]
    spread = al.delay_rate_pct.max() - al.delay_rate_pct.min()
    early, late = hr[hr.dep_hour <= 7].delay_rate_pct.mean(), hr[hr.dep_hour >= 17].delay_rate_pct.mean()
    long_band = dist.set_index("distance_band")

    lines = [
        "# Key findings", "",
        "> Generated by `src/analysis.py` from the SQL query library. **The dataset is synthetic** "
        "(see README), so these results demonstrate the method; they are not statements about real airlines or airports.", "",
        "## Headline KPIs", "",
        f"- **{int(k.total_flights):,}** flights across **{int(k.routes)}** routes and **{int(k.origin_airports)}** airports",
        f"- On-time performance **{k.on_time_pct:.1f}%**; delay rate **{k.delay_rate_pct:.1f}%**; cancellation rate **{k.cancel_rate_pct:.2f}%**",
        f"- Average arrival delay **{k.avg_arr_delay_min:.1f} min** per flight, **{k.avg_delay_when_delayed_min:.0f} min** when a flight is delayed; "
        f"**{int(k.total_delay_hours):,}** passenger-flight delay hours in total", "",
        "## 1. Which airlines experience the most delays?", "",
        f"- Worst: {air(0)}, {air(1)}, {air(2)}. Best: {air(len(al) - 1)} and {air(len(al) - 2)}.",
        f"- The gap between best and worst airline is **{spread:.1f} percentage points**.",
        f"- By business model: " + "; ".join(f"{r.airline_type} {r.delay_rate_pct:.1f}%" for r in ty.itertuples()) + ".", "",
        "## 2. Which airports have the highest delay rates?", "",
        "- Highest departure delay rates: " + ", ".join(f"**{r.airport_code}** ({r.dep_delay_rate_pct:.1f}%)" for r in ap.head(5).itertuples()) + ".",
        "- Lowest: " + ", ".join(f"{r.airport_code} ({r.dep_delay_rate_pct:.1f}%)" for r in ap.tail(3).itertuples()) + ".",
        "- Congested hubs (Chicago, New York, Philadelphia, Boston) and storm-exposed airports rank highest; "
        "dry, uncongested airports rank lowest.", "",
        "## 3. Which routes are most frequently affected?", "",
        "- Worst routes by delay rate (150+ flights): " + ", ".join(f"{r.route} ({r.delay_rate_pct:.0f}%)" for r in rt.head(5).itertuples()) + ".",
        f"- Worst airline-at-airport combination: **{hot.iloc[0].airline_code} at {hot.iloc[0].airport_code}** "
        f"({hot.iloc[0].dep_delay_rate_pct:.1f}% of departures late).", "",
        "## 4. When do delays increase?", "",
        f"- **Hour of day:** delay rate climbs from {best.delay_rate_pct:.1f}% ({int(best.dep_hour):02d}:00) to a peak of "
        f"**{worst.delay_rate_pct:.1f}%** ({int(worst.dep_hour):02d}:00). Flights before 08:00 average {early:.1f}% vs {late:.1f}% from 17:00 on.",
        f"- **Season:** {sworst.season} is worst ({sworst.delay_rate_pct:.1f}%). Worst month {mworst.month_name} ({mworst.delay_rate_pct:.1f}%), "
        f"best month {mbest.month_name} ({mbest.delay_rate_pct:.1f}%).",
        f"- **Worst single days:** " + ", ".join(f"{r.flight_date} ({r.delay_rate_pct:.0f}%)" for r in wd.head(3).itertuples())
        + " — regional weather events spill over into the whole network.", "",
        "## 5. What are the major reasons for delays?", "",
        "- Share of delay minutes: " + "; ".join(f"{r.cause} {r.pct_of_delay_minutes:.1f}%" for r in ca.itertuples()) + ".",
        "- Primary cause of delayed flights: " + "; ".join(f"{r.cause} {r.pct_of_delayed_flights:.0f}%" for r in cc.itertuples() if r.cause) + ".",
        f"- **Late-arriving aircraft is the largest single cause ({ca_m.loc['Late Aircraft', 'pct_of_delay_minutes']:.0f}% of delay minutes)**: "
        "it is the knock-on effect of earlier delays, which is why the delay rate snowballs through the day.",
        "- Cancellations: " + "; ".join(f"{r.reason} {r.pct_of_cancellations:.0f}%" for r in cn.itertuples()) + ".", "",
        "## 6. How can airlines improve operational performance?", "",
        f"1. **Break the delay chain.** Late aircraft drive {ca_m.loc['Late Aircraft', 'pct_of_delay_minutes']:.0f}% of delay minutes and the rate rises "
        f"from {best.delay_rate_pct:.0f}% to {worst.delay_rate_pct:.0f}% across the day. Add turnaround buffer to afternoon rotations, "
        "protect the first-wave departures, and position spare aircraft at hubs.",
        f"2. **Fix controllable causes first.** Carrier-caused delay is {ca_m.loc['Carrier', 'pct_of_delay_minutes']:.0f}% of minutes and "
        f"{al.iloc[0].airline_code} runs {al.iloc[0].delay_rate_pct - al.iloc[-1].delay_rate_pct:.1f} pp worse than {al.iloc[-1].airline_code}: "
        "target crew scheduling, maintenance planning and ground handling at the worst airline-airport combinations.",
        "3. **Re-time schedules at congested airports.** Spread banks at Chicago, New York and Philadelphia airports; avoid stacking departures into the 16:00–20:00 peak.",
        f"4. **Plan for weather and seasonality.** Weather is {ca_m.loc['Weather', 'pct_of_delay_minutes']:.0f}% of minutes but concentrated in a few event days. "
        "Pre-emptive cancellations and proactive rebooking limit the knock-on effect; extra reserve crews in peak summer and winter months.",
        f"5. **Use long sectors to recover time.** Flights recover about "
        f"{long_band.loc['Long (1,500+ mi)', 'avg_minutes_recovered_in_air']:.1f} min in the air on long routes vs "
        f"{long_band.loc['Short (<500 mi)', 'avg_minutes_recovered_in_air']:.1f} min on short ones — short sectors need more schedule padding.",
        "6. **Add live weather and flight-status feeds** (src/api) to move from reporting delays to predicting them.", "",
    ]
    return "\n".join(lines)


def run() -> dict[str, pd.DataFrame]:
    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    queries = load_named_queries(SQL_DIR / "analytical_queries.sql")
    conn = sqlite3.connect(DB_PATH)
    results: dict[str, pd.DataFrame] = {}
    try:
        for name, q in queries.items():
            results[name] = pd.read_sql_query(q["sql"], conn)
            results[name].to_csv(TABLE_DIR / f"{name}.csv", index=False)
    finally:
        conn.close()
    make_charts(results)
    (REPORT_DIR / "key_findings.md").write_text(build_findings(results), encoding="utf-8")
    return results


if __name__ == "__main__":
    res = run()
    print(f"Ran {len(res)} queries -> {TABLE_DIR}")
    print(f"Charts -> {FIG_DIR}")
    print(f"Findings -> {REPORT_DIR / 'key_findings.md'}")
