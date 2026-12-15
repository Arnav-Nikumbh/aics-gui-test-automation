# Defect: "Dual antenna fix" LED is grey or amber for the same status bits (OCT3-NS7700T)

| | |
|---|---|
| Found by | GEN-041 `Frame_Work_AICS2/tests/diagnostics_leds_test.py` (fails on it), run 2026-12-15 16:37 and 16:42 |
| Build | AICS v2 2.0.0-M1, descriptor OCT3-NS7700T 1.0.0 (cfb78f56a0e4), common status_words.json 1.0.0 |
| Products | OCT3-NS7700T only (checked for all 5 products with `status_model.disagreeing_repeats`) |
| Seen with | the simulator behind the fake device on the com0com pair (COM11 -> COM10), status words rewritten in the frames |
| Workbook | GEN-041 (Automated = No until fixed), Read me open point 15 |

## What the user sees

Diagnostics, tab "GNSS & Links", card GNSS, chip "Dual antenna fix". When the device reports **no** dual antenna fix,
the LED is sometimes **grey** ("Inactive") and sometimes **amber** ("No"). The data does not change; only the timing of
the frames decides which colour shows.

GEN-041 sent the same status words twice (set 1 and, at the end, set 1 again):

- insStatus 0x2885C91F, hwStatus 0xAF3BA92B, gpsStatus 0x6F9F6CB8, alignStatus 0x58: gpsStatus bit 15 = 0 and
  hwStatus bit 30 = 0.
- Set 1: the LED was **grey**. Set 1 again, about 2 minutes later: **amber**.
- An earlier run showed grey in 3 sets and amber in 2 sets with the bit clear.

All other 55 LEDs of the view matched their bits in every set (336 LED reads per run).

## Cause

The chip reads the same information from two status words:

| Source | Item | Kind | Bit clear shows |
|---|---|---|---|
| gpsStatus bit 15 (GPS_PARA) | `gps.dualAnt`, overridden in `descriptors/products/OCT3-NS7700T.json` | `active` | grey "Inactive" |
| hwStatus bit 30 (NAV_PARA1, NAV_PARA2, PURE_INS) | `hw.dualAntFix` (`duplicateOf: gps.dualAnt`) in `descriptors/common/status_words.json` | `ok` | amber "No" |

The OCT3 descriptor changed the kind of `gps.dualAnt` to `active` but left its repeat `hw.dualAntFix` as `ok`. With
the bit set both give green, so the problem only shows when there is no dual antenna fix.

`aics-app/.../views/StatusRow.java`, `newestIndicator`, decides which word to show. It uses the repeat (hwStatus) only
when that word is **strictly newer in milliseconds** than the chip's own word (gpsStatus). The device sends each
period's frames in one burst. If GPS_PARA and the last frame with hwStatus arrive in the same millisecond, the chip
shows gpsStatus (grey); if the burst crosses a millisecond, it shows hwStatus (amber).

## Suggested fix (for the team to choose)

1. **Descriptor only.** Give the two items the same kind on OCT3-NS7700T: either add an override of `hw.dualAntFix`
   with `"kind": "active"` to the OCT3 descriptor, or drop the `active` override of `gps.dualAnt` so both are `ok`
   (amber "No" without a fix, as on the other products). Which colour is right for "no dual antenna fix" is the team's
   call.
2. **Code (as well).** When a chip's two items have different kinds, `StatusPanel` could warn when the descriptors
   are loaded, so the next mismatch is found at build time.

## How to check a fix

```powershell
python Frame_Work_AICS2\tests\diagnostics_leds_test.py
```

The test passes when no chip's two source items give different colours for the same bits (worked out from the
descriptors for every bit value, so it does not depend on the random words) and every LED matches. Then set GEN-041 to
Automated = Yes in `AICS_v2_Test_Cases.xlsx`.
