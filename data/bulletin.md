# SB-2026-07 (synthetic): Outdoor fan not running on fixed-speed R32 split ACs

Synthetic service bulletin written for the FixSathi prototype. Not issued by any manufacturer.

## Symptom
Outdoor fan does not run while the compressor runs. The indoor unit blows air but does not cool.
Head pressure rises; the compressor may trip on overload after a few minutes. Sometimes the fan
hums, or starts only when the blade is pushed with an insulated stick (power OFF before touching).

## Most common cause
Across field reports for 1-2 ton fixed-speed units in summer, most "outdoor fan not running"
cases were a failed or weak **fan run capacitor** (typically 2.0-3.0 uF, 450 V). Heat and voltage
surges age these capacitors. Motor winding failures and supply faults are less common.
Inverter units usually have a DC fan motor driven by the PCB and no fan capacitor: do not apply
this bulletin to them.

## Diagnosis order (cheapest and safest first)
1. Look and listen (no tools): is the blade stuck, a wire loose or burnt, the capacitor bulged? Does the motor hum?
2. Power OFF, isolate, wait 3 minutes, discharge the capacitor with a resistor. Measure the fan capacitor with a capacitance meter. Replace if outside +/-10% of the rated value on its label.
3. Measure the fan motor winding resistance. Compare with the value in the manual. Open (infinite) or near zero = replace motor.
4. Only if 2 and 3 pass: check the supply to the fan (contactor, terminal block, PCB fan relay). This is a live test: senior engineer or extra care.

Never order a fan motor before the capacitor and the winding have been tested.

## R32 / R290 handling
- R32 is mildly flammable (A2L); R290 is highly flammable (A3). No flame, spark, smoking or brazing near the unit unless the system is recovered and purged with nitrogen.
- Ventilate the area. Use an electronic leak detector rated for the refrigerant, never a flame or a soap bubble test near live parts.
- Use recovery equipment and gauges rated for A2L/A3 refrigerants. Charge by weight, as liquid, to the nameplate amount.
- Keep a dry-powder or CO2 fire extinguisher within reach.
- R290 brazing or major pipe work: escalate to a senior engineer.

## Parts
- CAP-2.5: fan capacitor 2.5 uF 450 V (1.5 ton units)
- CAP-2.0 / CAP-3.0: fan capacitors for 1 ton / 2 ton units
- FM-15 / FM-10: outdoor fan motors for 1.5 ton / 1 ton units
- CONT-30: 30 A contactor
