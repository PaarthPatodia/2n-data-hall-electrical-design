# 1 MW Data Hall Electrical Design (Revision D)

> **Hypothetical design for learning.** This is a student portfolio study of an imaginary site in Amherst, MA. It has not been reviewed, approved or stamped by a licensed Professional Engineer and must not be used for construction, procurement or permitting. Equipment ratings are preliminary candidates pending vendor and utility data.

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
| Outage simulation | Full IT and cooling through a utility loss, either generator-bus fault with the spare available, and a running-generator trip. The double contingency (bus fault plus spare unavailable) runs on batteries for 1,200 s and is reported, not hidden |

Start with the [design report](report/Design_Report.pdf) (7 pages, references on page 7) and the [one-line drawing set](drawings/One_Line_Set_RevD.pdf) (3 sheets, ANSI D).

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

## Repository structure

```
.
├── design/        Design basis: basis.py (shared constants), design.md (operating design and SPOF review), sources.md (manufacturer references)
├── drawings/      One-line set: E-001 legend/notes, E-101 sources, E-102 distribution as DXF and DWG, combined PDF, and draw_cad.py (ezdxf generator)
├── workbook/      Electrical_Schedules.xlsx (formula-driven load, feeder, fault and fuel schedules) and its authoring script
├── study/         network_study.py (pandapower load flow + IEC 60909 fault study with ANSI hand checks) and results/ CSVs
├── simulation/    simulate.py (one-second outage model), check_cases.py (trace audits), eight CSV traces and summary.csv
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
python report/make_report.py        # rebuild report/Design_Report.pdf (after the two steps above)
python drawings/draw_cad.py         # rebuild the DXF sheets and One_Line_Set_RevD.pdf
python -m pytest -q                 # all regression tests
```

Run commands from the repository root. A clean checkout reproduces the simulation traces and study results bit for bit. Regenerated DXF and PDF files differ only in embedded timestamps.

The DWG files in `drawings/` were saved from the DXF sheets in AutoCAD and are not regenerated by the script. The workbook is the deliverable; `workbook/build.mjs` is kept as a record of how it was authored but depends on a tool that is not on the public npm registry. Changing a workbook cell does not rerun the Python models, so update `design/basis.py` and the workbook together.

## Modeling notes and limits

- Each CSV row covers the one-second interval starting at its timestamp. Battery energy is usable AC kWh at end of life; tank energy is thermal kWh.
- Generator qualification, chiller restart and ramp times are scenario inputs, not vendor-verified values. Subsecond transients, relay trip times and inverter-fed fault current are not modeled.
- Network impedances, cable lengths and generator X''d = 0.15 are study assumptions; interrupting ratings are candidates.
- Remaining shared single points of failure (cooling controls panel, chilled-water tank and headers, generator controls and bulk fuel) are listed in [`design/design.md`](design/design.md) with proposed mitigations.
- Final fault currents, selectivity, ATS withstand ratings, code review and utility/vendor acceptance are outstanding, as they would be at this stage of a real project.

## License

Code is released under the MIT License (see [LICENSE](LICENSE)). The design documents, drawings and report are a hypothetical, unstamped student design and carry the same not-for-construction disclaimer as above.
