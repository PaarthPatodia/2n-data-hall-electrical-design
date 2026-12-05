# Data Hall Project | Protection coordination and arc flash

> **Educational study, not PE reviewed.** Settings, curves and incident energies come from published Eaton, Caterpillar and IEEE data applied to a hypothetical design. They are not field settings and must not be used to label equipment or choose PPE.

Scripts: [`protection/coordination.py`](../protection/coordination.py), [`protection/arc_flash.py`](../protection/arc_flash.py), [`protection/devices.py`](../protection/devices.py) (device models), [`protection/ieee1584.py`](../protection/ieee1584.py) (IEEE 1584-2018 equations) and [`study/hand_calc.py`](../study/hand_calc.py) (independent per-unit check). Results are in `protection/results/` and the TCC figures in `docs/figures/tcc_*.png`. Path A is studied; path B is identical.

## Devices and settings (path A)

All low-voltage breakers are Eaton. The 480 V switchgear uses Magnum PXR power circuit breakers with PXR 25 LSI trip units. Feeders and PDU breakers are Power Defense molded-case breakers with PXR 25 trip units, and rack branches are Power Defense frame 2 fixed thermal-magnetic breakers. The 13.8 kV transformer primary breaker is tripped by an Eaton EDR-5000 relay.

| Device | Breaker / relay | Frame or plug (A) | Long delay Ir (A), time | Short delay | Instantaneous | Maintenance mode (ARMS) | Interrupting kA |
|---|---|---|---|---|---|---|---|
| 52-UA | EDR-5000, CT 200:5, 15 kV VCB | – | 51P 150 A, ANSI extremely inverse, TD 2.5 | – | 50P 3,000 A, 0 s | – | – |
| 52-TA | Magnum MPS-840 | 4,000 | 3,200, 4 s | 8,000 A, 0.40 s | OFF | 10,000 A | 85 |
| UPS-IN-A | Magnum MPS-825 | 2,500 | 2,500, 4 s | 3,750 A, 0.25 s | OFF | 6,250 A | 85 |
| BYP-A | Magnum MPS-820 | 2,000 | 2,000, 4 s | 6,000 A, 0.25 s | OFF | 5,000 A | 85 |
| UPS-OUT-A | Magnum MPS-820 | 2,000 | 2,000, 4 s | 6,000 A, 0.20 s | OFF | 5,000 A | 85 |
| CH-A | Power Defense PDG3, 600 A frame | 600 | 450, 4 s | 1,800 A, 0.20 s | 7,200 A (12 × In) | 1,500 A | 65 |
| MU-IN-A | Power Defense PDG3, 250 A frame | 250 | 250, 4 s | 1,000 A, 0.20 s | 4,400 A | 625 A | 65 |
| PDU-P-A1 | Power Defense PDG3, 600 A frame | 600 | 500, 4 s | 5,000 A, 0.10 s | 7,200 A | 1,500 A | 65 |
| PDU-S-A1 (415 V) | Power Defense PDG4, 800 A frame | 800 | 600, 4 s | 1,800 A, 0.10 s | 6,800 A (8.5 × In) | 2,000 A | 35 |
| R01-A (415 V) | Power Defense PDG2, 50 A fixed T/M | 50 | thermal | – | magnetic band 567–1,265 A | – | 35 |
| QG1 | Magnum MPS-825 | 2,500 | 2,000, 12 s | 4,400 A, 0.50 s | OFF | 6,250 A | 85 |
| QT (tie) | Magnum MPS-840 | 4,000 | 2,000, 12 s | 4,400 A, 0.50 s | OFF | 10,000 A | 85 |
| GF-A | Magnum MPS-840 | 4,000 | 3,600, 4 s | 7,200 A, 0.33 s | OFF | 10,000 A | 85 |

Every interrupting rating passes the maximum available fault at the line terminals (`fault_duty.csv`; the worst is 55.9 kA on 52-TA against 85 kA). Main and feeder instantaneous functions on the Magnum breakers are OFF so the short-delay bands can stack. Magnum breakers carry an 85 kA short-time rating, so they can hold a full fault for the short-delay time.

**How the time bands are stacked (fastest first):** rack breaker (about 0.01–0.025 s) → PDU secondary (0.10 s) → UPS output (0.20 s) → bypass, UPS input and chiller feeders (0.20–0.25 s) → generator feeder GF-A (0.33 s) → 52-TA (0.40 s) → generator breakers and tie (0.50 s). The 13.8 kV relay sits above 52-TA on an inverse curve and also stays below the transformer damage curve (margin 1.4 s) and above transformer inrush.

## Coordination results in plain language

Selective means that for every fault current up to the maximum, the upstream breaker's earliest trip time is later than the downstream breaker's latest clearing time, with Eaton's published tolerances on pickup and time. Results are in `selectivity.csv` and checks are in `protection_checks.csv`.

- **Utility mode and generator mode with two sets: selective everywhere except one spot.** The switchgear and feeder breakers coordinate across the full fault range.
Two gaps remain. They are kept visible on purpose: each has a clear cause, a limited consequence and a next design change to investigate.

| | Gap 1: close-in RPP fault | Gap 2: one generator running |
|---|---|---|
| Where | PDU-P-A1 (PDU primary) over R01-A (rack breaker) | QG1 and QT over GF-A, and QG1 over BYP-A |
| Selective to | 7.15 kA of 8.55 kA at the RPP bus | 4.17 kA of 5.58 kA (4.22 kA over BYP-A) |
| Cause | The Power Defense frame 3 has a fixed 7,200 A instantaneous override that cannot be turned off. A bolted fault right at the RPP bus, referred through the PDU transformer, can reach it. | After a running-set trip, the survivor's sustained fault current (Cat D1250 GC, 300 % = 5,640 A) is below GF-A's 7,200 A short-delay pickup, so GF-A falls back to its slow long-delay curve. QG1's 4,400 A short delay then trips first. |
| Consequence | A fault at the RPP bus itself (not a rack branch) can take out PDU A1 instead of one rack circuit. The racks stay up on cord B, so IT is not lost, but redundancy for those racks is. | A feeder fault while one set carries the hall can open the tie, so path A loses generator power and rides on its UPS battery. It can also open the surviving set's breaker, which has the same settings as QG1. Then both paths go to UPS battery and the chillers stop until spare G3 connects (45 s in the outage simulation, well inside the 1,200 s battery). Either way the outage is bigger than one feeder. |
| Next design change to investigate | Use a PDU primary breaker with a higher (or no) fixed override, such as a PDG4 800 A frame, or get Eaton tested selectivity data for this exact pair. Confirm that the larger frame still rides through PDU inrush. | Add voltage-restrained overcurrent (51V) on the generator using the EDR-5000's voltage-restraint function, so the generator breaker waits for the feeder. Or switch GF-A to a second PXR setting group with a lower short-delay pickup whenever only one set is online. Re-check arc flash either way, because it shares the same cause. |

- **Same-scope pairs not required to coordinate:** BYP-A and UPS-OUT-A both only feed the UPS-A output bus, and PDU-P-A1 and PDU-S-A1 are the two sides of one transformer. Tripping either loses the same load.

### Inverter-fed faults (UPS on battery, bypass unavailable)

The Eaton 9395XC is a current-limited source. The manual gives 150 % overload for 300 ms, about 2,256 A from the 1,504 A unit, and on a load fault it normally transfers to bypass. With bypass unavailable (for example on battery during a utility outage before the generators are on), the PDU secondary breaker clears an RPP fault in 0.10 s and the rack breaker clears a rack fault in 0.025 s, both inside the 300 ms window, and the UPS output breaker stays closed. The PDU primary breaker does **not** clear a fault on its own terminals from the inverter (7 s on its long delay), because its short-delay pickup was raised to 10 × Ir to ride through PDU inrush. That is a deliberate trade-off: the UPS-A output drops, and cord B carries the racks.

## Why the hand calculation does not match pandapower exactly

`study/network_study.py` has a `hand_checks()` function that matched pandapower to 0.000 %. It rebuilds the same IEC impedances that are given to pandapower, so it checks that the model was typed in correctly, not that the method is right. It is now labelled as a model set-up check.

`study/hand_calc.py` is the real check. It shares no code with the study, uses nameplate values rounded the way they are printed, NEC Chapter 9 Table 9 conductor impedances in ohms per 1,000 ft, and works in per unit on a 10 MVA base.

| Comparison | Expected difference | Result | Why |
|---|---|---|---|
| Hand IEC vs pandapower, utility-fed buses | under 0.1 % | 0.00–0.07 % | rounding of datasheet X/R and conductor data |
| Hand IEC vs pandapower, generator-fed buses | about 1 % | 0.2–1.4 % | pandapower applies the IEC generator factor K_G as an admittance correction; the hand method multiplies the generator impedance by K_G |
| IEC vs ANSI first-cycle | 4–8 % higher | +4.4 to +8.3 % | IEC voltage factor c = 1.10, partly offset by K_T (transformers) or adding K_G (generators) |

The generator now uses Caterpillar's published D1250 GC data (alternator E3875L4: X''d = 0.0726 pu, X2 = 0.118 pu, Ta = 0.026 s) instead of the old X''d = 0.15 assumption. Two-set generator fault current at GA rose from 27.3 kA to 53.3 kA, still below the 65 kA screen and the 85 kA Magnum rating. The worst 480 V fault is still 55.9 kA from the 500 MVA utility.

## Arc flash (IEEE 1584-2018)

`protection/ieee1584.py` implements IEEE 1584-2018 equations 1–25 and reproduces the Annex D.1 (4.16 kV) and D.2 (480 V) worked examples to the printed digits (`tests/test_protection.py`). `protection/arc_flash.py` takes the bolted fault from the study, computes full and reduced arcing current for VCB, VCBB and HCB electrodes, finds the clearing time from the device band at the current the device actually sees, and keeps the worst case. Generator-fed arcs follow the Cat decrement in 2 ms steps. Arc duration is capped at 2 s (IEEE 1584-2018 6.9.1). Working distances are 914 mm (15 kV switchgear), 610 mm (LV switchgear) and 457 mm (panelboards).

| Location | Mode | Maintenance mode OFF | Maintenance mode ON |
|---|---|---|---|
| TX-A 13.8 kV switchgear (52-UA 50P) | utility | 6.3 cal/cm², 0.11 s | – |
| 52-TA line side (cleared by 52-UA at 13.8 kV) | utility | **182 cal/cm², 1.9 s** | not available on the relay as set |
| SWBD-A bus (52-TA) | utility | 37.8 cal/cm², 0.40 s | 3.8 cal/cm², 0.04 s |
| SWBD-A bus (GF-A) | two generators | 13.8 cal/cm², 0.33 s | 2.7 cal/cm², 0.04 s |
| SWBD-A bus (GF-A) | one generator | 26.5 cal/cm², 2 s cap | 26.5 cal/cm² (ARMS pickup too high) |
| Generator bus GA (87B, 0.1 s assumed) | two generators | 9.6 cal/cm² | – |
| IT distribution (UPS-OUT-A) | utility | 17.0 cal/cm², 0.20 s | 3.4 cal/cm², 0.04 s |
| IT distribution | inverter | 1.3 cal/cm², 0.30 s | same |
| PDU 480 V input (PDU-P-A1) | utility | 6.0 cal/cm², 0.05 s | same |
| PDU 415 V secondary, line side of PDU-S-A1 | utility | **45.3 cal/cm², 2 s cap** | 1.4 cal/cm², 0.05 s |
| RPP panelboard (PDU-S-A1) | utility | 2.7 cal/cm², 0.10 s | 1.4 cal/cm², 0.05 s |
| RPP panelboard | inverter | 2.3 cal/cm², 0.30 s | same |
| Chiller ATS line terminals (CH-A) | utility | 2.7 cal/cm², 0.05 s | same |

The full table with arcing currents, configurations and boundaries is `protection/results/arc_flash.csv`.

What it means:

- **Maintenance mode is the biggest lever.** Eaton ARMS drops the SWBD-A bus from 37.8 to 3.8 cal/cm² and the IT distribution board from 17 to 3.4 cal/cm². Every Magnum breaker here is 1,200 A or larger, so NEC 240.87 (527 CMR 12.00 / NEC 2026) requires an arc energy reduction method. ARMS with its local status indicator is one of the listed methods (energy-reducing maintenance switching). Mode is switched on only while someone is working on live equipment, because its low pickup removes selectivity.
- **The 480 V terminals of the transformer are the worst spot (182 cal/cm²).** A fault on the line side of 52-TA is not seen by any 480 V breaker; it is cleared by the 13.8 kV relay, which sees the arcing current divided by the turns ratio and is slow. Live work there is not acceptable. Fixes would be an arc-flash light-sensor relay that trips 52-UA, transformer differential (87T), or a maintenance setting group on the EDR-5000 with a lower 50P.
- **The PDU secondary line side is 45 cal/cm² without maintenance mode.** The arcing current, seen through the PDU transformer, falls below PDU-P-A1's 5,000 A short delay (raised for inrush), so the breaker falls back to its long-delay curve. ARMS on PDU-P-A1 brings it to 1.4 cal/cm², but the PDU must not be re-energized with maintenance mode on, since 1,500 A is below the inrush.
- **One generator running is also slow (26.5 cal/cm²).** This is the same root cause as coordination Gap 2: a single set's sustained current is below GF-A's short delay, and the minimum ARMS setting (2.5 × 4,000 A) is above it too.
- **Inverter-fed arcs are small** because the UPS limits current to about 2.3 kA and stops after 300 ms. IEEE 1584 was validated on utility-type sources; using it for an inverter source is an approximation.

## Assumptions and limits

- Trip-band shapes are digitized from Eaton curves; clearing bands for Power Defense ARMS (0.02–0.05 s) and the 15 kV breaker time (5 cycles) are assumptions. The 87B clearing time (0.1 s) is assumed.
- Chiller feeders are Power Defense PDG3 600 A frame breakers set at 450 A, matching the Carrier 30RB210 maximum overcurrent protection (MOCP 450 A, MCA 422.9 A). The breaker rides through the 630.9 A compressor start current (51 s minimum at that current), and its short-delay and override pickups are above twice that current. The one-line (E-101, E-102), the workbook feeder schedule and this study all show the same 450 AT breaker. Carrier lists a 450 A recommended fuse size; NEC 440.22 allows either device up to the MOCP unless the nameplate requires fuses, so confirm against the final nameplate.
- Motor contribution is not included in arcing current. Busway and cable impedances are planning values. Inverter behaviour after 300 ms (shutdown) is assumed from the manual's overload table.
- A real study would use the utility's actual fault data, vendor-tested selectivity for every pair and field-verified working distances, and would be reviewed and stamped by a PE.
