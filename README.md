# Data Hall Project: 1 MW Data Hall Electrical Design

> **Hypothetical design.** This is a design study of a hypothetical site in Amherst, MA. It has not been reviewed, approved or stamped by a licensed Professional Engineer and must not be used for construction, procurement or permitting. Equipment ratings are preliminary candidates pending vendor and utility data.

**How do you keep a 1 MW data hall powered and cooled when a utility feed or a piece of equipment fails?**

This project answers that question with a complete preliminary electrical design, from two 13.8 kV utility services down to 40 dual-corded 25 kW server racks, plus the cooling plant that has to survive the same outage. Equipment is sized from manufacturer data (Caterpillar, Carrier, Vertiv, Eaton, EnerSys), and the design is checked three ways: a formula-driven Excel workbook, a pandapower load-flow and fault study, and a one-second Python outage simulation of eight failure scenarios.

## Summary for reviewers

| What | Result |
|---|---|
| Topology | 2N electrical paths (A/B), each 2,500 kVA 13.8 kV–480 V transformer, open-transition main ATS and 480 V switchboard carrying the full hall |
| Standby power | Three 1,250 kW Cat D1250 GC diesel sets on a sectionalized 4,000 A bus (GA/GB) with a normally closed tie, 87B bus differential and an interlocked spare (G3) |
| IT power | Dual 1,250 kVA double-conversion UPS (one per path), 8 × 300 kVA PDUs, 50 A 3-pole rack branches |
| Cooling ride-through | Chillers stay off batteries. Two 160 kVA mechanical UPS units carry fans, pumps and controls while a 42 m³ chilled-water tank (about 217 kWh usable) bridges compressor restart |
| Generator recovery peak | 2,012.9 kW against 2,500 kW for two running sets (80.5% per set) |
| Fault duty | Worst 480 V fault 55.9 kA (IEC 60909, 500 MVA utility, with motor allowance) against a 65 kA candidate rating. Every bus passes its screen |
| Load flow | Minimum bus voltage 0.966 pu and maximum branch loading 91.1% in the worst single-path case |
| Fuel | 15,000 L gives 24.6 h at the full recovery peak, about 28.5 h at the sustained two-chiller load |
| Generator load acceptance | Every step of the normal restart stays inside ISO 8528-5 G3 (largest 12.1% per set, 2.3% voltage dip). A running-set trip misses G3 until the shed is made faster and the UPS input current is limited; with that change every step passes |
| Common-cause reliability | Beta-factor model: 2N falls from 8.7 to 5.7 rack nines, and 2N, DR and catcher converge. Cooling (shared tank and headers) limits "powered and cooled" to about 4.3 nines |
| Outage simulation | Full IT and cooling through a utility loss, either generator-bus fault with the spare available, and a running-generator trip. The double contingency (bus fault plus spare unavailable) runs on batteries for 1,200 s and is reported, not hidden |

Start with the [design report](report/Design_Report.pdf) (9 pages, references on page 9) and the [one-line drawing set](drawings/One_Line_Set.pdf) (3 sheets, ANSI D).

## Figures

**One-line diagram, sheet E-101: utility, generation and 480 V switchboards**

![One-line E-101](docs/figures/one_line_sources.png)

**One-line diagram, sheet E-102: UPS, rack distribution and cooling**

![One-line E-102](docs/figures/one_line_distribution.png)

**Outage simulation: generator load and chilled-water tank reserve after utility loss**

![Outage simulation](docs/figures/outage_simulation.png)

In the nominal case the generators pick up the hall at 30 s, the compressors restart at 120 s and 195 s, and the tank never drops below 70%. If the chillers restart late (690 s), the tank empties at 614 s and the room sees a 48 kWh thermal shortfall. That is why chiller restart time is a design input, not a detail.

## Simulated cases

| Case | Generator pickup | Minimum tank | Outcome |
|---|---|---|---|
| Utility loss, N+1 generators | 30 s | 70.4% | Full IT and cooling |
| Chillers restart late | 30 s | 0% | Thermal shortfall from 614 s |
| GA bus fault, spare to GB (and mirror case) | 80 s | 62.3% | Full IT and cooling |
| GA bus fault, spare unavailable | Inhibited | 0% | Both UPS paths exhaust at 1,200 s |
| GA bus fault plus UPS-A output lost | Inhibited | 2.4% | Surviving UPS exhausts at 600 s |
| Running generator trips at 285 s | 30 s | 38.4% | Fast shed, spare qualifies, full service kept |
| Generator trips during tank recharge | 30 s | 45.0% | Fast shed, spare qualifies, full service kept |

Full per-second traces are in [`simulation/`](simulation/) and the summary in [`simulation/summary.csv`](simulation/summary.csv).

## Why 2N? Comparison with N+1 alternatives

[`comparison/compare_topologies.py`](comparison/compare_topologies.py) compares the 2N design with distributed redundant (three to make two, at 750 and 600 kVA), a block-redundant catcher with STSs, and parallel N+1. It covers equipment, installed kVA, capital cost, losses, IEEE 493 availability and the eight outage scenarios above. The write-up is [`design/topology_comparison.md`](design/topology_comparison.md).

![Topology comparison](docs/figures/topology_comparison.png)

| | 2N (current) | DR, 3 × 600 kVA | Catcher 2+1 | Parallel N+1 |
|---|---|---|---|---|
| Critical-power capex | $1.79M | −9.5% | +25% | −5.4% |
| Losses at 50% IT | 48.9 kW | 41.5 kW | 46.4 kW | 46.4 kW |
| Rack availability (independent failures) | 8.7 nines | 8.7 nines | 8.3 nines | 4.9 nines |
| Double contingency (bus fault, spare unavailable) | 1,200 s | 907 s | 600 s | 900 s |

Recommendation: keep 2N at 1 MW. Distributed redundant matches its availability for about 10% less critical-power capex, but it gives up about a quarter of the double-contingency ride-through unless the batteries are enlarged, and it needs rack-to-UPS load management. It becomes the better choice as the hall grows. Parallel N+1 puts a single switchboard behind both cords, and the catcher does not pay off at two blocks.

## Generator load acceptance and common-cause failures

[`generator/load_acceptance.py`](generator/load_acceptance.py) checks every load step in the outage traces against ISO 8528-5 class G3. It uses Caterpillar's published data for this package: the motor-starting curve, X'd, rotor inertia and BMEP. [`comparison/common_cause.py`](comparison/common_cause.py) adds beta-factor common-cause failures to the IEEE 493 model, using betas from NRC/INL data and IEC 61508-6. The write-up, including why the IEC hand checks match pandapower exactly, is [`design/transients_and_common_cause.md`](design/transients_and_common_cause.md).

| Load event (per running set) | Step | Voltage dip | Verdict |
|---|---|---|---|
| Pickup and UPS rectifier walk-in | 5.7%, then 4.7%/s | 0.7% | G3 |
| Chiller compressor start (Carrier ICF inrush) | 12.1% | 2.3% | G3 |
| Running set trips; survivor after 100 ms shed | 25.8% after 141% for 100 ms | 3.1% | Misses G3 (about 13% frequency dip) |
| Same, with 50 ms shed and UPS input limit 85% for 45 s | 11.6% | 1.4% | G3 |

| Rack availability, nines | Independent | Beta-factor (base) |
|---|---|---|
| 2N | 8.69 | 5.70 |
| Distributed redundant | 8.69 | 5.70 |
| Parallel N+1 | 4.86 | 4.80 |

Same-model UPS modules and main ATSs are the main common-cause contributors, so vendor and firmware diversity between A and B is worth more than extra topology. Caterpillar publishes no frequency-dip data for this set, so frequency is screened against an assumed 25% G3 step size. The 20% and 37% sensitivities are in `generator/results/`.

## Repository structure

```
.
├── design/        Design basis: basis.py (shared constants), design.md (operating design and SPOF review), topology_comparison.md, sources.md (manufacturer references)
├── drawings/      One-line set: E-001 legend/notes, E-101 sources, E-102 distribution as DXF and DWG, combined PDF, and draw_cad.py (ezdxf generator)
├── workbook/      Electrical_Schedules.xlsx (formula-driven load, feeder, fault and fuel schedules) and its authoring script
├── study/         network_study.py (pandapower load flow + IEC 60909 fault study with ANSI hand checks) and results/ CSVs
├── simulation/    simulate.py (one-second outage model), check_cases.py (trace audits), eight CSV traces and summary.csv
├── comparison/    compare_topologies.py (2N vs DR, catcher and parallel N+1: cost, losses, IEEE 493 availability, outage cases), common_cause.py (beta-factor common-cause failures) and results/ CSVs
├── generator/     load_acceptance.py (ISO 8528-5 G3 load-step screen for the Cat D1250 GC sets) and results/ CSVs
├── report/        Design_Report.pdf, make_report.py and the outage figure
├── tests/         pytest regression tests (run by .github/workflows/tests.yml)
└── docs/figures/  Images used in this README
```

## How to run

The design basis and outage simulation need only the Python standard library. Everything else needs the packages in `requirements.txt` (tested on Python 3.12 and 3.13).

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python simulation/simulate.py       # regenerate the eight outage traces and summary.csv
python simulation/check_cases.py    # audit traces: machine states, shedding, energy conservation
python study/network_study.py       # load flow and fault study -> study/results/
python comparison/compare_topologies.py   # 2N vs N+1 alternatives -> comparison/results/
python comparison/common_cause.py   # beta-factor common-cause availability -> comparison/results/common_cause_*.csv
python generator/load_acceptance.py # ISO 8528-5 G3 load-step screen -> generator/results/
python report/make_report.py        # rebuild report/Design_Report.pdf (after the steps above)
python drawings/draw_cad.py         # rebuild the DXF sheets and One_Line_Set.pdf
python -m pytest -q                 # all regression tests
```

Run commands from the repository root. A clean checkout reproduces the simulation traces and study results bit for bit. Regenerated DXF and PDF files differ only in embedded timestamps.

The DWG files in `drawings/` were saved from the DXF sheets in AutoCAD and are not regenerated by the script. The workbook is the deliverable; `workbook/build.mjs` is kept as a record of how it was authored but depends on a tool that is not on the public npm registry. Changing a workbook cell does not rerun the Python models, so update `design/basis.py` and the workbook together.

## Modeling notes and limits

- Each CSV row covers the one-second interval starting at its timestamp. Battery energy is usable AC kWh at end of life; tank energy is thermal kWh.
- Generator qualification, chiller restart and ramp times are scenario inputs, not vendor-verified values. Generator transients are screened step by step against ISO 8528-5 G3 (generator/), not simulated dynamically. Relay trip times and inverter-fed fault current are not modeled.
- Network impedances, cable lengths and generator X''d = 0.15 are study assumptions; interrupting ratings are candidates.
- Remaining shared single points of failure (cooling controls panel, chilled-water tank and headers, generator controls and bulk fuel) are listed in [`design/design.md`](design/design.md) with proposed mitigations.
- Final fault currents, selectivity, ATS withstand ratings, code review and utility/vendor acceptance are outstanding, as they would be at this stage of a real project.

## License

Code is released under the MIT License (see [LICENSE](LICENSE)). The design documents, drawings and report describe a hypothetical, unstamped design and carry the same not-for-construction disclaimer as above.
