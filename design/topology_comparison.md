# Data Hall Project | 2N compared with N+1 alternatives

`comparison/compare_topologies.py` compares the current 2N critical-power design with four alternatives on equipment, installed kVA, capital cost, losses, availability and the eight outage scenarios in `simulation/`. It uses only the standard library and writes `comparison/results/`. Run it from any directory.

**Scope.** Everything upstream of the UPS input feeders is the same in all five options and is left unchanged: the two 13.8 kV services, the two 2,500 kVA transformers, the main ATSs and 480 V switchboards, the three-generator split bus and the whole mechanical plant, including MU-A/B. Those parts are still inside the availability and loss models, so the absolute numbers cover the whole chain from the utility to the rack, but the differences come only from the UPS-to-rack distribution. Racks stay dual-corded, 40 × 25 kW.

## Options

| Option | Arrangement |
|---|---|
| **2N** (current) | UPS-A on switchboard A and UPS-B on B, 1,250 kVA each. Every rack has one cord on each. Either UPS carries the hall alone. |
| **DR 750** | Distributed redundant, three to make two. Three 750 kVA UPS (the smallest Eaton 9395XC frame). Racks in groups of 14/13/13 take one cord from each UPS of a pair (1-2, 2-3, 3-1). UPS-3 is fed through an ATS from either switchboard. Six 400 kVA PDUs, so installed PDU kVA matches 2N. |
| **DR 600** | The same layout with right-sized 600 kVA frames (for example Eaton 9395P-600). |
| **Catcher** | Block redundant 2+1. Two 750 kVA block UPS units and one reserve (catcher) UPS. Each PDU has a 400 A STS, preferring its block UPS and transferring to the catcher. |
| **Parallel N+1** | Three 750 kVA modules on one paralleling output switchboard, which feeds both PDU sets. The UPS input comes through an ATS from either switchboard. |

Every UPS battery is sized for ten minutes at the worst load that UPS sees after any single UPS failure. This is the same rule as the 2N basis.

## Results

| | 2N | DR 750 | DR 600 | Catcher | Parallel N+1 |
|---|---|---|---|---|---|
| UPS modules × kVA | 2 × 1,250 | 3 × 750 | 3 × 600 | 3 × 750 | 3 × 750 |
| Installed UPS kVA | 2,500 | 2,250 | 1,800 | 2,250 | 2,250 |
| PDUs × kVA | 8 × 300 | 6 × 400 | 6 × 400 | 8 × 300 | 8 × 300 |
| Installed transformer kVA (incl. 2 × 2,500 utility) | 7,400 | 7,400 | 7,400 | 7,400 | 7,400 |
| STS / UPS-input ATS / UPS output boards | 0 / 0 / 2 | 0 / 1 / 3 | 0 / 1 / 3 | 8 / 1 / 3 | 0 / 1 / 1 |
| Battery, usable kWh | 338 | 256 | 256 | 254 | 254 |
| UPS loading, normal / worst single failure | 41% / 81% | 46% / 69% | 57% / 87% | 68% / 68% | 45% / 68% |
| Critical-power capex, installed | $1.79M | $1.75M (−2.4%) | $1.62M (−9.5%) | $2.25M (+25%) | $1.70M (−5.4%) |
| Chain losses at 100% / 50% IT | 66.1 / 48.9 kW | 63.0 / 46.0 kW | 58.4 / 41.5 kW | 63.6 / 46.4 kW | 63.6 / 46.4 kW |
| Loss cost per year at 50% IT | $102,500 | $96,500 | $87,000 | $97,200 | $97,200 |
| Rack availability (nines) | 8.69 | 8.71 | 8.71 | 8.28 | 4.86 |
| Rack downtime, min/yr | 0.0011 | 0.0010 | 0.0010 | 0.0028 | 7.29 |
| Maintain any UPS or output board without dropping a rack? | Yes | Yes | Yes | Yes | No: the shared output board needs a wraparound bypass |

### Outage scenarios

The generator side is unchanged, so pickup times, chiller restarts and tank results match `simulation/summary.csv` for every option. Only the IT battery behaviour differs.

| Scenario | 2N | DR 750 / 600 | Catcher | Parallel N+1 |
|---|---|---|---|---|
| Utility loss, late chillers, running-set trips (5 cases) | Full service | Full service | Full service | Full service |
| GA bus fault, spare to GB (and mirror) | Full service. UPS-A runs to end of discharge at 1,200 s, then UPS-B carries 81% | Full service. UPS-1 reaches end of discharge at 911 s | Full service. UPS-1 ends at 600 s, STS moves its cords to the catcher | Full service. Modules move to switchboard B through their ATS |
| GA bus fault, spare unavailable (pickup inhibited) | IT lost at **1,200 s** | IT lost at **907 s** | IT lost at **600 s** | IT lost at **900 s** |
| GA bus fault plus loss of the UPS output board that feeds path A | IT lost at 600 s | IT lost at 600 s | IT lost at 600 s | IT lost at **0 s** (one board feeds both cords) |

## What the numbers mean

**Availability.** The model enumerates every state of the blocks that matter to one rack and uses IEEE 493 failure rates and repair times. Once each rack has two independent cords, 2N and distributed redundant come out the same: 8.7 nines, with a rack outage once in more than 100,000 years from independent failures. IEEE 493-2007 Table 8-1 shows the same pattern for dual-corded loads: 0.9999913 for 2N, 0.9999914 for 2(N+1) and 0.9999912 for DR. The catcher loses about 0.4 nines, because the STS sits in series with each cord and the catcher's input ATS matters whenever a block UPS is out. Parallel N+1 loses almost four nines. Its single input ATS and single output board are single points of failure, and together they cause more than 99% of its modeled outages. In 2N and DR the largest contributors are the common main ATS and 480 V switchboards, about 31% each. Those are the same in every option.

These absolute nines are far too optimistic for a real site. The model assumes independent failures, perfect switching and short IEEE 493 repair times. It leaves out common-cause failures, human error, firmware faults and long transformer replacement. Use it to compare designs and find single points of failure, not to predict how often the site goes down.

**Cost.** UPS modules, batteries and PDUs make up most of the critical-power capex. DR 750 saves little because the 9395XC family starts at 750 kVA, so each unit runs at only 46%. Right-sized 600 kVA frames save about $170k (−9.5%) and 7.4 kW of losses at 50% IT, worth about $15,000 a year at Massachusetts commercial rates. The catcher costs the most at this size because it needs eight STSs and still has three UPS units. Catcher designs pay off in multi-megawatt halls with many blocks sharing one reserve. Parallel N+1 is cheaper, but the saving comes from removing the second distribution path.

**Ride-through.** In 2N one UPS can carry the hall, so 2N has the largest battery: 338 kWh against 254–256 kWh. That explains the 1,200 s against about 900 s in the double contingency. In the catcher design the reserve battery sits idle until a block fails, and the catcher can stand in for only one block. So when both block batteries end together at 600 s, both sides move to the catcher, overload it and it trips. Raising DR 600 to 2N's battery energy costs about $56k installed and still leaves it about 6% cheaper than 2N.

## Recommendation

**Keep 2N for this 1 MW hall.** The capex and availability figures are scenario estimates, and the sensitivity below shows the recommendation holds across their plausible ranges. 2N ties distributed redundant on availability and has the longest battery ride-through in the double contingency. It also has the simplest operation: two physically separate paths, either UPS able to carry the hall, and no rack-to-UPS load balancing to manage. Its premium over a right-sized DR is about $170k, roughly 1% of a $17.6M/MW greenfield build, and about $15,000 a year in losses. At 1 MW that buys a lot of operational simplicity.

**DR 600 is the value-engineering alternative.** Use it if UPS capex or efficiency becomes a driver, or as the hall grows past about 2–3 MW, where three-to-make-two runs at 67% utilization against 50% and the savings scale. It needs load management rules (each UPS below 67% of the pair loads), a third UPS input ATS and, if the 1,200 s double-contingency ride-through must be kept, an extra 82 kWh of battery. **Do not use parallel N+1** for a dual-corded hall at this tier. Its shared input and output switchgear undo the benefit of dual cords. **The catcher** does not pay off below several blocks.

## Scenario estimates: which assumptions matter

The dollar values and nines above are **scenario estimates**, not predictions. UPS, battery, PDU, STS, ATS and switchboard prices are planning assumptions, the common-cause betas are literature ranges, and the shared chilled-water tank has no public failure data. `comparison/scenario_sensitivity.py` asks whether any plausible value of those assumptions changes the recommendation or exposes a weakness. Results: `comparison/results/scenario_sensitivity.csv`.

| Assumption and range | What happens | Changes the recommendation? |
|---|---|---|
| Each planning price ±30%, one at a time | DR 3 × 600 stays 8.4–10.3% cheaper than 2N | No |
| All prices at the ±30% bound that favours 2N | DR saving shrinks to 5.2% | No |
| One price moved 0–5× on its own | Only the UPS input ATS (at 4.6×) erases the DR saving | No |
| Common-cause betas, independent to high | 2N and DR stay tied (8.69 to 5.35 nines); 2N's lead over parallel N+1 shrinks from 3.8 to 0.6 nines | No, but it exposes a weakness: same-model UPS and ATS pairs dominate |
| Shared tank and header outages, 0.001–0.05 per year | Cooling 4.5 to 3.8 nines; powered and cooled 4.5 to 3.8 nines for 2N | No, but it exposes a weakness: above 0.0007 per year (one 24 h outage every ~1,400 years) cooling, not power, limits the hall |

What this means:

- **The cost ranking is robust; the size of the saving is not.** DR 3 × 600 is cheaper than 2N in every price scenario, by 5 to 10%. Keeping 2N is a choice to pay that premium for the longer double-contingency ride-through (1,200 s against about 900 s) and simpler operation. It doesn't depend on the price assumptions.
- **Betas change the absolute nines by about three, but not the ranking.** What they expose is that same-model UPS and ATS pairs dominate the downtime. Vendor or firmware diversity between A and B is the next thing to investigate.
- **The shared chilled-water tank and headers are the real limit.** For any outage rate a designer would accept as plausible, cooling unavailability exceeds 2N electrical unavailability. Isolation valves, looped headers and a tank bypass are worth more than any further electrical change.

## Data and assumptions

- Failure rates and repair times: IEEE Std 493-2007 Table 10-4 (PREP survey data). Utility MTBF 4,478 h and MTTR 1.32 h: IEEE 493-2007 subclause 8.6.1. The item codes are in `comparison/results/reliability_data.csv`. Where an item has no recorded failures the table gives a time-truncated rate and MTTR 0, so the mean downtime is used. The UPS module is modeled as rectifier + inverter (E32-000, E25-000) between two drawout breakers, with no credit for static bypass. The PREP UPS class has only four recorded failures.
- Transformer losses: DOE efficiency levels in 10 CFR 431.196 (2016 standard). Liquid-immersed 2,500 kVA is 99.53% at 50% load. Low-voltage dry-type 300 kVA is 99.02% at 35% load, and 400 kVA is interpolated as 99.08%. The model assumes no-load loss equals load loss at the test point.
- UPS losses: 97% at rated load (design basis), with an assumed 1% of rating as no-load loss. Replace both with Eaton partial-load curves when available.
- Electricity: 23.93 ¢/kWh, Massachusetts commercial average for November 2025 (EIA Electric Power Monthly Table 5.6.A).
- Costs: transformer list prices are from the Giga Energy online catalog (2,500 kVA from $88,000; 2,000 kVA from $79,000). UPS ($230/kVA at 1,250 kVA, scaled by kVA^0.8), battery ($500 per usable kWh), PDU ($55,000 at 300 kVA, scaled by kVA^0.6), STS ($40,000), ATS ($35,000), output boards and feeders are planning assumptions, not quotes. Installation is a 1.35 multiplier. `cost_low_usd` and `cost_high_usd` apply ±30%. Large-UPS prices are only available by quote, so request budgetary pricing before relying on the dollar values. The ranking is driven mostly by equipment counts and kVA.
- Maintenance exposure: 8 h per year of planned work on each UPS module and output board (assumption).
- Outage model: racks share load equally between live cords. A UPS without input power runs on battery until end of discharge, then drops out. A UPS loaded beyond its rating trips. For 2N this gives the same unserved-IT times as `simulation/simulate.py` (1,200 s and 600 s). Unlike `simulate.py`, the model does not move load to the energized path at pickup.
