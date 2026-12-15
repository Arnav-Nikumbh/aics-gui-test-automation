# Defect: Configuration shows internal field names instead of setting names (OCT3-NS7700T, OCT2-NS7300D-01A)

| | |
|---|---|
| Found by | OCT-019 `Frame_Work_AICS2/tests/oct3_setting_names_test.py` (fails on it), run 2026-12-15 13:31 |
| Build | AICS v2 2.0.0-M1, descriptors OCT3-NS7700T 1.0.0 (cfb78f56a0e4), OCT2-NS7300D-01A 1.0.0 (982381523698) |
| Products | OCT3-NS7700T: 37 fields; OCT2-NS7300D-01A: 32 fields. PLX2-NS10, PLX3-N, OCT3-NS7710-HP: none |
| Seen with | the simulator (`run-simulator.ps1 -Product OCT3-NS7700T`); the texts come from the descriptor, so hardware shows the same |
| Workbook | OCT-019 (Automated = No until fixed), OCT open point 1 |

## What the user sees

Tooltips and Save messages name a setting by its descriptor field name, for example `refHeading`, `minSog` or `ip`,
instead of the name the row shows ("Reference system heading", "GNSS speed threshold", "INS IP address").

Steps (OCT3-NS7700T): connect, open Configuration.

1. Magnetometer tab, hover the Reference system heading box.
   - Expected: "Reference system heading: -180 to 360 deg".
   - Shown: **"refHeading: -180 to 360 deg"**.
2. Type 400 into the box and press Save.
   - Expected: "Reference system heading must be between -180 and 360 deg. Nothing was saved."
   - Shown: **"refHeading must be between -180 and 360 deg. Nothing was saved."** The red cross on the row has the same
     text.
3. Platform tab, GNSS speed threshold -1, then Save.
   - Shown: **"minSog must be between 0 and - m/s. Nothing was saved."**
4. Sensor tab, Barometric pressure offset 1001, then Save.
   - Shown: **"offset must be between -1000 and 1000 Pa. Nothing was saved."**
5. Ethernet tab, INS IP type Static, INS IP address first box 256, then Save.
   - Shown: **"ip value should be between 0 to 255. Nothing was saved."**
   - The address boxes' tooltips read "ip, byte 1" ... "ip, byte 4", "mask, byte 1" ..., "gw, ...", "mac, byte 1" ...
     "mac, byte 6".

OCT-019 read the tooltips of 39 boxes on OCT3-NS7700T. 30 of them use an internal name (24 different texts), and so
do all 4 messages tried:

- "refHeading: -180 to 360 deg"
- "offset: -1000 to 1000 Pa"
- "scale: -50000 to 50000 m/pulse"
- 22 address boxes, "ip / mask / gw / mac, byte n" (Server IP's boxes repeat INS IP's "ip, byte 1" ... "ip, byte 4")
- "port: 1 to 65535 " (Server port and INS TCP server port)
- "sa: 0 to 255 "
- "canId: 0 to 536870911 " (Speed identifier and Gear identifier)

Some names are shared by several settings, so the user cannot tell from the message which setting it means:

- "offset": Barometric pressure offset, Dual antenna heading offset, Speed offset;
- "port": both TCP ports;
- "on": six switches;
- "sources": four measurement sequences.

## Cause

In the AICS v2 source, `aics-core/src/main/java/com/aeronsystems/aics/core/device/DescriptorLoader.java` line 367 uses
the field's `name` when the field has no `"label"`:

```java
return new FieldDef(fieldName, node.path("label").asText(fieldName), ...
```

The OCT descriptors leave out `"label"` on most single-field settings. Every text built from `field.label()` then shows
the internal name:

- **tooltips:**
  - `TextEditor` ("<label>: <min> to <max> <unit>");
  - `OctetsEditor` ("<label>, byte <n>").
- **messages and red crosses:**
  - `ValueCodec`: "must be between", "must be a whole number", "value is not in the allowed list";
  - `SettingText`: "enter a value", "enter a number", "type ...", "enter a hexadecimal number";
  - `OctetsEditor`: "fill every box", "value should be between 0 to 255";
  - `ChoiceEditor`, `SegmentedEditor`, `ChipChoiceEditor`, `PriorityEditor`: "priority n is used twice", "choose at
    least one source";
  - `PropertyWriter`: "Rejected by device (<label> is <value>)".
- **list fields shown as a table:** `SettingTable`.

## Fields without a label

OCT3-NS7700T (37). "Where" says where the internal name shows: a tooltip, and messages on a refused Save.

| Tab | Setting (row name) | Internal name shown | Where |
|---|---|---|---|
| Output | RS232 / RS422 CH1 / RS422 CH2 / GNSS RTK baud rate | baud | messages |
| Output | RS422 CH1 termination | on | messages |
| Output | NMEA talker ID | talker | messages |
| Output | Heading output format | fmt | messages |
| Magnetometer | Reference system heading | refHeading | tooltip, messages |
| Platform | Constellation | mask | messages (the "select at least 1" message uses the setting name: "Constellation: select at least 1", GEN-059) |
| Platform | GNSS speed threshold | minSog | messages (no tooltip: no maximum) |
| Platform | Dual antenna heading offset | offset | messages |
| Platform | Horizontal speed / Vertical speed / Position / Altitude measurement sequence | sources | messages |
| Platform | ZUPT | on | messages |
| Platform | ZUPT disable speed | speed | messages (no tooltip: no maximum) |
| Sensor | Barometric pressure offset | offset | tooltip, messages |
| Sensor | Use pressure Vd for pure position | on | messages |
| Sensor | Odometer | on | messages |
| Sensor | Odometer scaling | scale | tooltip, messages |
| Ethernet | INS IP type | type | messages |
| Ethernet | INS IP address | ip | 4 box tooltips, messages |
| Ethernet | Subnet mask | mask | 4 box tooltips, messages |
| Ethernet | Gateway | gw | 4 box tooltips, messages |
| Ethernet | Server IP | ip | 4 box tooltips, messages |
| Ethernet | MAC address | mac | 6 box tooltips, messages |
| Ethernet | Server port | port | tooltip, messages |
| Ethernet | INS TCP server port | port | tooltip, messages |
| Ethernet | Device type | type | messages |
| CAN | CAN output | on | messages |
| CAN | CAN termination | on | messages |
| CAN | J1939 source address | sa | tooltip, messages |
| CAN | Speed identifier | canId | tooltip, messages |
| CAN | Gear identifier | canId | tooltip, messages |
| CAN | Speed offset | offset | messages |
| CAN | Speed scaling | scale | messages |

OCT2-NS7300D-01A (32 fields):

- **Output:** Heading output format (format).
- **Platform:**
  - Select constellation (mask), Select platform (platform);
  - GNSS speed threshold (threshold), ZUPT (enable), ZUPT disable speed (speed);
  - the five measurement sequences (sources);
  - INS mode (mode), Levelling time (seconds).
- **Sensor:** Barometric pressure offset (offset), Use pressure Vd for pure position (enable), Odometer (enable),
  Odometer scaling (scale).
- **Ethernet:**
  - INS IP type (type), INS IP address (ip), Subnet mask (mask), Gateway (gateway), Server IP (ip);
  - Server TCP port (port), INS TCP port (port), Device type (role), MAC address (mac).
- **CAN:** CAN output (enable), J1939 source address (sa), Speed identifier (id), Gear identifier (id), Speed offset
  (offset), Gear data index (index).

## Suggested fix (for the team to choose)

1. **Descriptors only.** Add a `"label"` to each field above in `descriptors/products/OCT3-NS7700T.json` and
   `OCT2-NS7300D-01A.json`. For a single-field setting this is normally the setting's name. No code change; the
   descriptors' hashes change, which About shows (GEN-003 reads the expected values from the build, so it follows).
2. **Code.** When a field has no `"label"` and is the only shown field of its setting, use the setting's name. This
   covers future descriptors too. Fields of settings with several fields (e.g. Lever arm "X / Y / Z") keep their own
   labels.

## Related (not this defect)

- A field with only one limit prints "-" for the missing one: "minSog must be between 0 and - m/s" (`ValueCodec`
  `formatLimit`, OCT-020). The workbook asks whether these speeds should have a maximum at all.
- Number boxes without a unit end their tooltip with a space: "port: 1 to 65535 " (`TextEditor` appends " " + the empty
  unit).

## How to check a fix

```powershell
python Frame_Work_AICS2\tests\oct3_setting_names_test.py
```

The test passes when no box tooltip uses an internal name and the four messages start with the setting's name. Then
set OCT-019 to Automated = Yes in `AICS_v2_Test_Cases.xlsx`. OCT-018 and GEN-056 check only the limits and units of
these texts, so they keep passing either way.
