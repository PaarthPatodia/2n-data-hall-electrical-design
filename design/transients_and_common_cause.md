# Data Hall Project | Generator load acceptance and common-cause reliability

> Educational study of a hypothetical design. Not reviewed or stamped by a licensed Professional Engineer. Not for construction.

Two questions the steady-state models could not answer:

1. Is every load step in the outage sequence likely to keep the Cat D1250 GC sets inside ISO 8528-5 performance class G3, on a screening basis?
2. How many nines are left once redundant equipment is allowed to fail together, and which assumptions drive that answer?

**Status of these results.** Both parts are screening and scenario estimates. They do not demonstrate G3 compliance or predict site availability.

- **Frequency.** Frequency dip is not published for this generator. The screen assumes the largest step that holds G3 is 25% of rating, from ISO 8528-5 BMEP guidance, and scales frequency dip linearly from there.
- **Voltage.** Voltage dip comes from Cat's published motor-starting curve.
- **Set trips.** A set trip uses a rotor-only swing equation with no governor or excitation model.
- **What would confirm it.** Cat's transient test data or a dynamic simulation would be needed to show compliance.
- **Availability.** The availability numbers depend on literature beta factors and an assumed tank outage rate. `comparison/scenario_sensitivity.py` shows which of those change a conclusion.

Scripts: [`generator/load_acceptance.py`](../generator/load_acceptance.py) and [`comparison/common_cause.py`](../comparison/common_cause.py). Both use only the Python standard library and read the existing simulation traces and the IEEE 493 model, so nothing upstream changed.

## 1. Generator transient and load acceptance

### Data used

| Input | Value | Source |
|---|---|---|
| Rating | 1,250 ekW, 1,563 kVA, 480 V, standby | Cat D1250 GC spec sheet LEHE20274, package EM7601 |
| Load acceptance claims | "Conforms to ISO 8528-5 G3 load acceptance requirements"; "Accepts 100% block load in one step"; "Meets NFPA 110 start time & block load requirements" | LEHE20274 |
| Transient reactance X'd, T'd | 0.1539 pu, 0.271 s | Cat generator data, frame E3875L4 (dated 2026-03-30) |
| Motor starting capability | 1,071 kVA at 10% dip, 1,652 kVA at 15%, 2,304 kVA at 20% (0.6 pf, per set) | same |
| Alternator rotor inertia | 24.32 kg m² (engine flywheel not published, ignored) | same |
| Engine BMEP | 409 psi (2,820 kPa) at 1,250 ekW | same |
| G3 limits | Frequency dip 7%, recovery 3 s; voltage dip 15%, recovery 4 s; rejection +10% f, +20% V | ISO 8528-5 Table 4 |
| Chiller start | ICF 630.9 A at 460 V = 503 kVA per 30RB210 | Carrier 30RB-27PD p.48 |
| UPS input | Power factor ≥ 0.99; input current limit adjustable on generator; "On Generator" input gives slower walk-in and inhibits ESS | Eaton 9395XC manual 164001079 |

Caterpillar does not publish frequency-dip data for this model. ISO 8528-5 Figure 6 sets the guide size of the first load step from BMEP, and Caterpillar's worked example (white paper LEXE22885) gives a 37% first step for a 2,130 kPa engine. Scaling by BMEP gives about 28% for the C32. The screen uses **25% of rating as the largest step that holds G3** and reports 20% and 37% as sensitivities.

### Method

Each load event in the eight one-second traces is turned into a per-set step. Voltage dip is read from Cat's 0.6 pf motor-starting curve, which overstates the dip for 0.99 pf UPS load, so it is conservative. A transient-reactance hand check, dip = x'd·s/(1 + x'd·s), runs beside it. The two agree within 0.2 points on every step in the sequence. Frequency dip and recovery scale linearly from the G3 limits at the 25% step. When a set trips, the swing equation (H = 0.346 s, rotor only) gives the frequency fall during the shed delay. This is a screen, not a dynamic simulation.

### Results (two sets on line unless noted)

| Event | Per-set step | Voltage dip | Frequency dip (est.) | Verdict |
|---|---|---|---|---|
| Pickup: support load and first second of UPS walk-in | 5.7% | 0.7% | 1.6% | Within G3 (screen) |
| UPS rectifier walk-in, worst 1 s | 4.7% | 0.6% | 1.3% | Within G3 (screen) |
| Compressor start, CH01/CH02/CH03 (ICF inrush) | 12.1% | 2.3% | 3.4% | Within G3 (screen) |
| UPS battery recharge enabled | 3.0% | 0.4% | 0.8% | Within G3 (screen) |
| Running set trips at 285 s, G2 alone after shed | 25.8% | 3.1% | 13.2% | Outside G3 (screen) |
| Running set trips at 420 s (during recharge) | 16.0% | 1.9% | 13.3% | Outside G3 (screen) |
| Walk-in defeated (UPS on bypass or ECO at transfer) | 48.3% | 6.0% | 13.5% | Outside G3 (screen) |
| Utility returns, both paths retransfer at once | −80.5% (rejection) | – | – | Vendor data |

On this screen the normal restart sequence stays inside G3 with wide margin. The 10 s walk-in and the 75 s compressor stagger already do the job. No step overloads a set.

**The running-set trip is the weak point.** Before the shed opens, the surviving set carries 141% (285 s) or 161% (420 s) of its rating. At a 100 ms shed, the rotor alone loses 6 to 9% of speed, which uses most of the 7% G3 budget before the governor responds. The steady-state simulation could not show this.

### Proposed sequence changes (re-checked with the same screen)

These are design changes worth investigating, not proven fixes. With the step limit at 20% instead of 25%, the fixed sequence no longer screens entirely inside G3 (`generator/results/g3_step_sensitivity.csv`). The result rests on the assumed step size until Cat transient data replaces it.

| Change | Result |
|---|---|
| Wire the generator 86 lockout contacts directly to the chiller, pump and charger shunt trips (50 ms shed). The same trip signal sets the Eaton UPS input current limit to 85% until spare set G3 is on line. | The 285 s trip becomes an 11.6% step with a 6.2% estimated dip and screens inside G3. The batteries carry 178 kW for 45 s (2.2 kWh of 338 kWh). |
| Same change for a trip during tank recharge (UPS limit 90%) | 6.6% step, 6.3% dip: inside G3 on the screen |
| Wire the "On Generator" input on every 9395XC so ECO is inhibited on generator, and close main ATS-B 10 s after ATS-A | If walk-in is still defeated, each block is half the hall (24.1%): inside G3 on the screen at the 25% assumption, outside at 20% |
| Retransfer path A, then path B 60 s later | Each rejection drops to 40% of rating. Confirm against Cat's 100% load-rejection test data |

### NFPA 110

The data hall loads are NEC Article 702 optional standby loads, so the 30 s pickup is a design choice and not a code limit. NFPA 110 Type 10 (load within 10 s) applies only to Article 700 emergency loads. If the building's egress lighting or other life-safety loads are served from this plant, give them a separate emergency transfer switch. That switch should close on the first set to qualify, which Cat states meets the NFPA 110 start time. Do not wait for the second set.

### What would replace the assumptions

Cat transient data for EM7601 (TMI or a factory load-step report, including 100% rejection), the engine flywheel inertia, the Carrier compressor count and locked-rotor kVA for the selected 30RB, and the Eaton walk-in rate and input-current-limit range on generator.

## 2. Common-cause reliability (beta-factor)

The IEEE 493 comparison gives 2N about 8.7 nines, but only by treating two UPS modules of the same make and firmware, or two ATSs of the same model, as statistically independent. The beta-factor model splits each failure rate into an independent part (1 − β)λ and a common-cause event βλ that fails every member of the group at once. Structure functions, failure rates and repair times are unchanged from `compare_topologies.py`. With every β at zero, the model reproduces its results exactly, and a test checks this.

| Group | Members | β low / base / high | Source |
|---|---|---|---|
| Utility services | NA, NB | 0 / 10% / 30% | Assumption (one utility, shared weather); replace with feeder outage history |
| Generators | G1–G3 | 1% / 2.1% / 5% | Emergency diesel generator α₂, CCCG 2, from ICDE data (Kang et al., KNS 2017). Shared fuel and maintenance are the dominant causes |
| Generator bus, paralleling controls, 87B | GA, GB | 0.5% / 2% / 5% | IEC 61508-6 Table D.4, logic-subsystem range |
| Main ATS + 480 V switchboard | PA, PB | 1% / 5% / 10% | IEC 61508-6 Table D.4, final-element range |
| UPS modules | UA/UB, U1–U3, M1–M3 | 1% / 5% / 10% | same |
| UPS output boards, PDUs and panels | O*, CA/CB | 1% / 2% / 10% | same (passive equipment at base 2%) |
| Chillers and primary pumps | CH01–03, PP01–03 | 1% / 2.42% / 10% | INL/EXT-21-62940 Rev. 1, ALL-MDP-FR-NR α₂ + α₃, CCCG 3 |

SINTEF A26922 (2015) measured field betas of 11 to 20% for safety-system final elements, above the IEC design range. The high case is therefore not pessimistic.

### Rack availability (nines, scenario estimates)

| Topology | Independent | β low | β base | β high | Powered and cooled, base |
|---|---|---|---|---|---|
| 2N (current) | 8.69 | 6.34 | **5.70** | 5.35 | 4.25 |
| Distributed redundant (750 and 600 kVA) | 8.69 | 6.34 | 5.70 | 5.35 | 4.25 |
| Catcher 2+1 | 8.28 | 6.34 | 5.70 | 5.35 | 4.25 |
| Parallel N+1 | 4.86 | 4.85 | 4.80 | 4.75 | 4.16 |

What it means:

- **Common cause costs 2N about three nines.** At base betas the rack goes from 0.0011 to 1.2 minutes of expected downtime a year. The UPS pair adds 0.60 min/yr and the main ATSs 0.36 min/yr. Generator, generator-bus and utility common cause add almost nothing to availability because they only matter while both utility feeds are down.
- **Topology matters less, and diversity matters more.** 2N, DR and the catcher all collapse to the same 5.70 nines because one UPS firmware fault takes out every module however they are arranged. 2N still beats parallel N+1, but by about 0.9 nines rather than almost 4. Lowering β costs little capex: stagger UPS firmware updates and maintenance between A and B, buy the A and B ATSs from different vendors or controller generations, and keep separate battery strings and rooms.
- **Generators on demand.** A separate check uses INL 2020 data: fail to start 2.22E-3 per demand, fail to load and run 3.31E-3 per hour. At base betas a dual-utility outage defeats two of three sets about 5.2E-5 times a year, once in roughly 19,000 years. Generator common cause doubles that rate relative to independent sets. This is the scenario where shared bulk fuel matters: separate day tanks and transfer pumps reduce β, not λ.
- **Cooling is now the weak link.** Two of three chillers with β = 2.42% and INL chiller run-failure data give about 4.6 nines before the shared chilled-water tank and headers are counted. No public failure data was found for the tank and headers, so their outage rate is a sensitivity. At 0.01 outages per year with a 24 h repair, cooling falls to 4.27 nines, and "powered and cooled" is about 4.25 nines for every dual-path topology. The design.md SPOF list (one cooling controls panel, one tank and header system) is the place to spend money next, ahead of more electrical redundancy.
- **Scenario check.** `comparison/scenario_sensitivity.py` runs the betas from independent to high, every planning price at ±30% and the tank and header outage rate from 0.001 to 0.05 per year. None of them changes the recommendation (keep 2N; DR 3 × 600 is the value option). Two weaknesses show up: same-model UPS and ATS pairs, and the shared tank and headers. See [topology_comparison.md](topology_comparison.md).

## 3. Why the IEC hand checks match pandapower exactly

`study/results/hand_checks.csv` shows the IEC hand calculation and pandapower agreeing to 0.00% at every bus. That is expected, and it does not show that the fault study is right. Both calculations implement the same IEC 60909 equivalent-voltage-source method (c = 1.10, the same transformer correction K_T = 0.95·c/(1 + 0.6·x_T), the same generator correction K_G) on the same impedances, in a radial network with a single source. With no meshed paths, no load-flow initialisation and no iterative solve, pandapower is doing exactly the arithmetic of the hand check. The two can differ only by floating-point rounding. The comparison is useful as a check that the network is entered correctly: no wrong per-unit base or swapped impedance. It does not test whether the method or the data is right.

Real differences come from changing the method or the data, and the repository already shows both:

- The ANSI/IEEE first-cycle column (E = 1.0 pu, no c or K factors) differs from IEC by 7 to 9% at the 480 V buses.
- In this study, Cat's tested voltage-dip curve and the x'd formula differ by about 0.1 point at the actual steps and by about 1 point (14.2% versus 13.3%) for a step equal to the full set rating. One comes from a test, the other from a reactance.
- The generator subtransient reactance was assumed (0.15 pu). Cat's published X''d for this alternator is 0.0726 pu, which roughly doubles the generator-mode fault current. `study/network_study.py` now uses the Cat data: two-set fault current at GA went from 27.3 kA to 53.3 kA.

An independent check would use a different method, such as the MVA method or a full ANSI C37 E/X calculation with X/R multipliers. It could also use different data, such as vendor impedances or a commercial tool like ETAP or SKM. Agreement within a few percent would then mean something. `study/hand_calc.py` is now that check: a per-unit calculation with no shared code and NEC Chapter 9 conductor data. It agrees within 0.1% on utility-fed buses and about 1% on generator-fed buses; see [protection.md](protection.md).

## References

1. Caterpillar, D1250 GC (60 Hz) spec sheet LEHE20274-09 and generator data, package EM7601, frame E3875L4. Generator data in the D1250 GC submittal: https://www.depco.com/wp-content/uploads/2026/05/D1250GC-Submittal.pdf
2. Caterpillar, *Transient Performance Specifications for Diesel Generator Sets*, LEXE22885-00 (2024). https://www.cat.com/en_US/by-industry/electric-power/Articles/White-papers/transient-performance-specifications-for-diesel-generator-sets.html
3. ISO 8528-5, *Reciprocating internal combustion engine driven a.c. generating sets, Part 5: Generating sets*, Table 4 (operating limit values) and Figure 6 (load steps versus BMEP). Limits cross-checked in Cummins *Transient Performance of Generating Sets* (https://mart.cummins.com/imagelibrary/data/assetfiles/0058629.pdf) and Kohler/Rehlko *ISO 8528-5 and Generator Transient Performance*.
4. NFPA 110, *Standard for Emergency and Standby Power Systems* (Type 10, Level 1).
5. Carrier, 30RB-27PD Product Data, p.48. Eaton, 9395XC UPS Installation and Operation Manual 164001079 (already in design/sources.md).
6. IEC 61508-6:2010 Annex D, Table D.4 (β 0.5–5% logic, 1–10% sensors and final elements), as summarised in SINTEF A26922, *Common Cause Failures in Safety Instrumented Systems* (2015). https://www.sintef.no/globalassets/project/pds/reports/sintef-a26922-common-cause-failures-in-safety-instrumented-systems-beta....pdf
7. Idaho National Laboratory, *CCF Parameter Estimations, 2020 Update*, INL/EXT-21-62940 Rev. 1 (2022). https://nrcoe.inl.gov/publicdocs/CCF/ccfparamest2020rev1.pdf
8. Idaho National Laboratory, *Industry-Average Performance for Components and Initiating Events at U.S. Commercial Nuclear Power Plants: 2020 Update*, INL/EXT-21-65055. https://nrcoe.inl.gov/publicdocs/AvgPerf/AvgPara2020.pdf
9. D. Kang et al., *Estimation of Alpha Factor Parameters for Emergency Diesel Generator*, Korean Nuclear Society (2017). https://www.kns.org/files/pre_paper/17/66%EA%B0%95%EB%8C%80%EC%9D%BC.pdf
10. IEEE Std 493-2007 (Gold Book), Table 10-4, as used in compare_topologies.py.
