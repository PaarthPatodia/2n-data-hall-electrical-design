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
| Fault duty | Worst 480 V fault 55.9 kA (IEC 60909, 500 MVA utility, with motor allowance) against a 65 kA candidate rating. Two-generator fault at GA is 53.3 kA with Cat D1250 GC alternator data. Every bus passes its screen |
| Protection | Eaton Magnum PXR, Power Defense and EDR-5000 settings. Selective in utility and two-generator modes, with two open gaps (close-in RPP faults above 7.15 kA, and one generator running); see the gap table below. Every breaker's interrupting rating passes. Chiller feeders are 450 AT breakers on the drawings, schedule and study alike |
| Arc flash | IEEE 1584-2018 (matches the Annex D examples). Maintenance mode (ARMS) cuts the 480 V switchboard from 37.8 to 3.8 cal/cm²; the transformer secondary terminals (182 cal/cm²) are no live-work zones |
| Load flow | Minimum bus voltage 0.966 pu and maximum branch loading 91.1% in the worst single-path case |
| Fuel | 15,000 L gives 24.6 h at the full recovery peak, about 28.5 h at the sustained two-chiller load |
| Generator load acceptance (screening estimate) | On a simplified step screen, the normal restart stays inside ISO 8528-5 G3 (largest step 12.1% per set, 2.3% voltage dip). A running-set trip screens outside G3. A faster shed plus a UPS input-current limit brings it back inside the screen at the assumed 25% step limit, but not at 20%. This is not demonstrated compliance |
| Common-cause reliability (scenario estimate) | With base betas, 2N falls from 8.7 to 5.7 rack nines, and 2N, DR and catcher converge. Across the beta, price and tank-outage ranges the recommendation doesn't change, but the shared tank and headers limit "powered and cooled" to 3.8–4.5 nines |
| Outage simulation | Full IT and cooling through a utility loss, either generator-bus fault with the spare available, and a running-generator trip. The double contingency (bus fault plus spare unavailable) runs on batteries for 1,200 s and is reported, not hidden |

Start with the [design report](report/Design_Report.pdf) (11 pages, references on page 11) and the [one-line drawing set](drawings/One_Line_Set.pdf) (3 sheets, ANSI D).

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
| Critical-power capex (planning prices) | $1.79M | −9.5% | +25% | −5.4% |
| Losses at 50% IT | 48.9 kW | 41.5 kW | 46.4 kW | 46.4 kW |
| Rack availability (independent failures) | 8.7 nines | 8.7 nines | 8.3 nines | 4.9 nines |
| Double contingency (bus fault, spare unavailable) | 1,200 s | 907 s | 600 s | 900 s |

These are scenario estimates: UPS, battery, PDU, STS, ATS and switchboard prices are planning assumptions, not quotes. [`comparison/scenario_sensitivity.py`](comparison/scenario_sensitivity.py) varies every planning price by ±30%, the common-cause betas from independent to high, and the shared chilled-water tank outage rate from 0.001 to 0.05 per year.

| Assumption | Range | Effect | Changes the recommendation? |
|---|---|---|---|
| Planning prices | ±30% each, and all at the worst bound | DR 3 × 600 stays 5–10% cheaper than 2N | No |
| Common-cause betas | independent to high | 2N and DR tie; 2N's lead over parallel N+1 shrinks from 3.8 to 0.6 nines | No; exposes same-model UPS/ATS pairs as the weakness |
| Shared tank and header outages | 0.001–0.05 per year | Cooling limits the hall above 0.0007 per year | No; exposes the tank and headers as the real limit |

Recommendation: keep 2N at 1 MW. Distributed redundant matches its availability for about 5–10% less critical-power capex in every price scenario, but it gives up about a quarter of the double-contingency ride-through unless the batteries are enlarged, and it needs rack-to-UPS load management. It becomes the better choice as the hall grows. Parallel N+1 puts a single switchboard behind both cords, and the catcher does not pay off at two blocks.

## Generator load acceptance and common-cause failures

[`generator/load_acceptance.py`](generator/load_acceptance.py) screens every load step in the outage traces against ISO 8528-5 class G3. It is a simplified step-response screen, not a dynamic simulation, and its verdicts are screening estimates, not demonstrated compliance. It uses Caterpillar's published data for this package: the motor-starting curve, X'd, rotor inertia and BMEP. [`comparison/common_cause.py`](comparison/common_cause.py) adds beta-factor common-cause failures to the IEEE 493 model, using betas from NRC/INL data and IEC 61508-6. The write-up, including why the IEC hand checks match pandapower exactly, is [`design/transients_and_common_cause.md`](design/transients_and_common_cause.md).

| Load event (per running set) | Step | Voltage dip | Verdict |
|---|---|---|---|
| Pickup and UPS rectifier walk-in | 5.7%, then 4.7%/s | 0.7% | Within G3 (screen) |
| Chiller compressor start (Carrier ICF inrush) | 12.1% | 2.3% | Within G3 (screen) |
| Running set trips; survivor after 100 ms shed | 25.8% after 141% for 100 ms | 3.1% | Outside G3 (screen; about 13% estimated frequency dip) |
| Same, with 50 ms shed and UPS input limit 85% for 45 s | 11.6% | 1.4% | Within G3 at the 25% step limit; outside at 20% |

| Rack availability, nines (scenario estimate) | Independent | Beta-factor (base) |
|---|---|---|
| 2N | 8.69 | 5.70 |
| Distributed redundant | 8.69 | 5.70 |
| Parallel N+1 | 4.86 | 4.80 |

Same-model UPS modules and main ATSs are the main common-cause contributors, so vendor and firmware diversity between A and B is worth more than extra topology. What the generator screen assumes: Caterpillar publishes no frequency-dip data for this set, so the largest step that holds G3 is assumed to be 25% of rating (from ISO 8528-5 BMEP guidance), and frequency dip scales linearly from there. Voltage dip comes from Cat's motor-starting curve, and a set trip uses a rotor-only swing equation with no governor model. The 20% and 37% sensitivities are in `generator/results/`. Cat transient test data or a dynamic model would be needed to show compliance; the sequence changes are designs to investigate, not proven fixes.

## Protection coordination and arc flash

[`protection/coordination.py`](protection/coordination.py) sets and checks the Eaton devices on path A: an EDR-5000 relay on the 13.8 kV breaker, Magnum PXR power breakers with PXR 25 trip units in the 480 V switchgear, and Power Defense breakers for feeders, PDUs and rack branches. Trip bands use Eaton's published curves and tolerances, and every pair is checked in utility, two-generator and one-generator modes and with the UPS inverter as the only source. [`protection/arc_flash.py`](protection/arc_flash.py) runs IEEE 1584-2018 at each bus using those clearing times, with maintenance mode off and on. The write-up, settings tables and plain-language explanation of the gaps are in [`design/protection.md`](design/protection.md).

![TCC, utility path](docs/figures/tcc_utility_path.png)

| Finding | Result | What it means |
|---|---|---|
| Switchgear and feeders | Selective to the maximum fault in utility and two-generator modes | One fault trips one breaker |
| UPS inverter as source | Rack and PDU secondary breakers clear inside the 300 ms current limit | Rack faults do not take down the UPS output |
| Arc flash, 480 V switchboard | 37.8 cal/cm² normal, 3.8 cal/cm² in maintenance mode | ARMS meets NEC 240.87 on the 1,200 A and larger breakers |

**Open protection gaps.** These two are kept visible on purpose:

| Gap | Cause | Consequence | Next design change to investigate |
|---|---|---|---|
| Close-in RPP fault: PDU primary over rack breaker is selective only to 7.15 kA of 8.55 kA | The Power Defense frame 3 breaker has a fixed 7,200 A instantaneous override; a bolted fault at the RPP bus, seen through the PDU transformer, reaches it | PDU A1 trips instead of one rack circuit. Racks stay up on cord B, but lose their redundancy | A PDU primary frame with a higher (or no) fixed override, or Eaton tested selectivity data for this pair, re-checked against PDU inrush |
| One generator running: generator breaker and tie are selective over GF-A only to 4.17 kA | One set's sustained fault current (300 % = 5,640 A) is below GF-A's 7,200 A short-delay pickup, so GF-A falls back to its slow long-delay curve | A feeder fault on path A can open the tie (path A loses generator power) or the surviving set's breaker (both paths go to UPS battery and the chillers stop until spare G3 connects) instead of one feeder | Voltage-restrained overcurrent (51V) on the generator via the EDR-5000, or a one-set PXR setting group on GF-A; re-check arc flash (26.5 cal/cm² in this mode) |

[`study/hand_calc.py`](study/hand_calc.py) is an independent per-unit fault calculation with no shared code. It lands within 0.1% of pandapower on utility-fed buses and about 1% on generator-fed buses, and shows IEC currents 4 to 8% above the ANSI method, as expected from the IEC voltage factor.

## Repository structure

```
.
├── design/        Design basis: basis.py (shared constants), design.md (operating design and SPOF review), topology_comparison.md, sources.md (manufacturer references)
├── drawings/      One-line set: E-001 legend/notes, E-101 sources, E-102 distribution as DXF and DWG, combined PDF, and draw_cad.py (ezdxf generator)
├── workbook/      Electrical_Schedules.xlsx (formula-driven load, feeder, fault and fuel schedules) and its authoring script
├── study/         network_study.py (pandapower load flow + IEC 60909 fault study), hand_calc.py (independent per-unit check) and results/ CSVs
├── protection/    devices.py (Eaton device models), coordination.py (settings, selectivity, TCCs), ieee1584.py and arc_flash.py, results/ CSVs
├── simulation/    simulate.py (one-second outage model), check_cases.py (trace audits), eight CSV traces and summary.csv
├── comparison/    compare_topologies.py (2N vs DR, catcher and parallel N+1: cost, losses, IEEE 493 availability, outage cases), common_cause.py (beta-factor common-cause failures), scenario_sensitivity.py (which assumptions change the recommendation) and results/ CSVs
├── generator/     load_acceptance.py (ISO 8528-5 G3 load-step screening estimate for the Cat D1250 GC sets) and results/ CSVs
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
python study/hand_calc.py           # independent per-unit hand calculation (standard library only)
python protection/coordination.py   # protection settings, selectivity and TCC figures -> protection/results/
python protection/arc_flash.py      # IEEE 1584-2018 arc flash -> protection/results/arc_flash.csv
python comparison/compare_topologies.py   # 2N vs N+1 alternatives -> comparison/results/
python comparison/common_cause.py   # beta-factor common-cause availability -> comparison/results/common_cause_*.csv
python comparison/scenario_sensitivity.py  # price, beta and tank-outage sensitivity -> comparison/results/scenario_sensitivity.csv
python generator/load_acceptance.py # ISO 8528-5 G3 load-step screen -> generator/results/
python report/make_report.py        # rebuild report/Design_Report.pdf (after the steps above)
python drawings/draw_cad.py         # rebuild the DXF sheets and One_Line_Set.pdf
python -m pytest -q                 # all regression tests
```

Run commands from the repository root. A clean checkout reproduces the simulation traces and study results bit for bit. Regenerated DXF and PDF files differ only in embedded timestamps.

The DWG files in `drawings/` were saved from the DXF sheets in AutoCAD and are not regenerated by the script. The workbook is the deliverable; `workbook/build.mjs` is kept as a record of how it was authored but depends on a tool that is not on the public npm registry. Changing a workbook cell does not rerun the Python models, so update `design/basis.py` and the workbook together.

## Modeling notes and limits

- Each CSV row covers the one-second interval starting at its timestamp. Battery energy is usable AC kWh at end of life; tank energy is thermal kWh.
- Generator qualification, chiller restart and ramp times are scenario inputs, not vendor-verified values. Generator transients are screened step by step against ISO 8528-5 G3 (generator/), not simulated dynamically. Relay trip times and inverter-fed fault current are covered by the protection study (protection/).
- Network impedances and cable lengths are study assumptions; generator impedance is Cat D1250 GC alternator data; interrupting ratings are candidates. Protection settings and arc-flash results are educational and not PE reviewed.
- Remaining shared single points of failure (cooling controls panel, chilled-water tank and headers, generator controls and bulk fuel) are listed in [`design/design.md`](design/design.md) with proposed mitigations.
- Vendor-tested selectivity for every pair, ATS withstand ratings, code review and utility/vendor acceptance are outstanding, as they would be at this stage of a real project.

## License

Code is released under the MIT License (see [LICENSE](LICENSE)). The design documents, drawings and report describe a hypothetical, unstamped design and carry the same not-for-construction disclaimer as above.
