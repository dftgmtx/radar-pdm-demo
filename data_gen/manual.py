"""A short FICTIONAL maintenance manual for the FGR-100 (Fictional Ground Radar).

Nothing here describes a real system. Part numbers, procedures and limits
are invented for the demo. The manual is chunked by '## ' headings for
retrieval, so keep each section self-contained.
"""

MANUAL = r"""# FGR-100 Fictional Ground Radar — Field Maintenance Manual (Demo Edition)

FICTIONAL DOCUMENT FOR DEMONSTRATION ONLY. All systems, limits, part numbers and procedures are invented.

## 1.1 Purpose and Scope

This manual covers organizational-level maintenance of the FGR-100 fictional ground radar unit. It is written for field maintenance technicians and maintenance supervisors. It covers the cooling subsystem, transmitter group, power supply group and built-in test (BIT). Depot-level repairs are out of scope.

## 1.2 Safety Summary

Always place the unit in MAINTENANCE STANDBY before opening any cabinet. Allow the transmitter group to cool for at least 20 minutes after operation; heat-sink surfaces can exceed safe touch temperatures. Coolant is a glycol-water mix: wear gloves and eye protection, and collect spills in an approved container. Never bypass a thermal interlock.

## 2.1 Cooling Subsystem Overview

The cooling subsystem is a closed liquid loop. The coolant pump assembly (P/N FX-CP-210) circulates coolant through the transmitter cold plates and a fan-assisted heat exchanger. The flow sensor (P/N FX-FS-115) reports coolant flow in liters per minute (L/min). Normal flow is 40–44 L/min. The low-flow alarm trips at 30 L/min. Coolant supply temperature is normally 28–38 °C depending on ambient conditions; the high-temperature alarm trips at 44 °C.

## 2.2 Cooling Subsystem Degradation Patterns

Coolant pump wear usually appears as a slow, steady loss of flow over several days, not a sudden drop. Because the loop removes less heat, coolant temperature rises next, followed by transmitter temperature. Technicians often see these as separate, unrelated alarms. Treat any combination of declining flow with rising coolant and transmitter temperatures as a cooling-loop problem first. A failed flow sensor, by contrast, shows a sudden step or a flat-lined reading while temperatures stay normal.

## 2.3 FI-201 Fault Isolation: Low or Declining Coolant Flow

Symptoms: coolant flow below 38 L/min or declining trend; may be accompanied by rising coolant and transmitter temperatures.
Step 1. Check the coolant reservoir level sight glass. If low, top up with coolant (P/N FX-CL-001) and inspect for leaks before continuing.
Step 2. Inspect the inlet strainer (P/N FX-ST-040). Clean or replace if more than 25% blocked.
Step 3. Compare the flow sensor reading against the loop pressure differential gauge. If the gauge shows normal differential pressure while the sensor reads low, suspect the flow sensor (go to FI-205).
Step 4. If differential pressure is also low and the strainer is clear, the coolant pump assembly is degraded. Replace the coolant pump assembly (P/N FX-CP-210) per R-210. Also replace the pump seal kit (P/N FX-SK-211).
Step 5. After replacement, bleed the loop per R-215 and confirm flow returns to 40–44 L/min under load.
Estimated time: 3.5 labor hours for pump replacement, plus 1 hour for bleed and checkout.

## 2.4 FI-205 Fault Isolation: Suspect Flow Sensor

Symptoms: flow reading changes abruptly, reads zero, or disagrees with differential pressure while temperatures stay normal.
Step 1. Reseat the sensor connector J-115.
Step 2. If the reading is still inconsistent, replace the flow sensor (P/N FX-FS-115).
Note: Replacing the flow sensor will NOT correct a genuine loss of flow. Field history shows repeat visits when the sensor was replaced for a degraded pump.

## 2.5 R-210 Coolant Pump Assembly Replacement

Place the unit in MAINTENANCE STANDBY. Close loop isolation valves V-1 and V-2. Drain the pump housing into an approved container. Disconnect the pump power connector J-210. Remove four mounting bolts and the pump assembly. Install the new pump (P/N FX-CP-210) with a new seal kit (P/N FX-SK-211). Torque bolts to the value on the pump label. Reconnect J-210, open V-1 and V-2, and bleed per R-215.

## 2.6 R-215 Cooling Loop Bleed and Checkout

Run the pump in maintenance mode for 10 minutes with the bleed valve open until no air is visible. Close the bleed valve. Top up coolant. Return to operation and confirm flow of 40–44 L/min and coolant temperature trending toward normal within 30 minutes.

## 3.1 Transmitter Group Overview

The transmitter group converts prime power to RF output. It is mounted on liquid-cooled cold plates and depends on the cooling subsystem. Normal transmitter temperature is 50–64 °C. Above 66 °C the transmitter enters THERMAL FOLDBACK and automatically reduces RF output to protect itself. The high-temperature alarm trips at 74 °C.

## 3.2 FI-301 Fault Isolation: Low RF Output

Symptoms: RF output below 97% of nominal.
Step 1. Check transmitter temperature. If above 66 °C, the reduced output is thermal foldback, not a transmitter fault. Do not replace transmitter modules; go to FI-201 to address cooling.
Step 2. If temperature is normal, run BIT test T-30 and follow the reported module code.
Step 3. Replace the indicated transmitter module (P/N FX-TM-330) only if BIT confirms a module fault at normal temperature.

## 3.3 FI-310 Fault Isolation: High Transmitter Temperature

Symptoms: transmitter temperature above 64 °C.
Step 1. Check coolant flow and coolant temperature. If flow is declining or coolant temperature is high, the cause is almost always the cooling loop; go to FI-201.
Step 2. If cooling is normal, inspect cold-plate thermal pads (P/N FX-TP-312) for damage.
Step 3. Check heat-exchanger fans (P/N FX-FN-220) for correct operation.

## 4.1 Power Supply Group

The power supply group provides a regulated 48 V DC bus. Normal bus voltage is 47.5–48.5 V. The low-voltage alarm trips at 46.5 V. Brief dips during mode changes are normal. A sustained low voltage indicates a failing power supply module (P/N FX-PS-410).

## 5.1 Built-In Test (BIT) Error Counts

BIT reports a count of soft errors per interval. A few soft errors per hour is normal. A rising error count that tracks transmitter temperature indicates thermal stress, and the root cause should be investigated at the cooling loop rather than by replacing the modules that report errors.

## 6.1 Deferring Maintenance

When a repair is deferred, supervisors should record the risk. For cooling-loop degradation, the main risk is the transmitter reaching thermal foldback and then the high-temperature alarm, which forces a shutdown. Deferral is generally acceptable only if forecast flow stays above the 30 L/min alarm limit for the full deferral period with margin, and the spare pump assembly is confirmed available.

## 6.2 Spare Parts Policy

Each site should hold at least one coolant pump assembly (FX-CP-210) and two seal kits (FX-SK-211). If a site has no stock, request a lateral transfer from the nearest site; typical transfer time is 1–2 days. New orders have long lead times.
"""


def write_manual(path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(MANUAL.strip() + "\n", encoding="utf-8")
