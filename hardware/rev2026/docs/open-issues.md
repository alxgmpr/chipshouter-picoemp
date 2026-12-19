# Open issues — Rev-2026

Known-imperfect things in the current design. Both gates pass
(94 of 95 tests — see ERC below; DRC 0 errors, 0 unconnected, 0 schematic-parity issues, and one
accepted `line_width` warning for the outline-font title block), so
nothing here is a DRC failure — these are the problems no rule models.

Last reviewed 2026-12-17.

---

## Layout

**Shield fit, measured in 3D on 2026-12-17** (after the Rev B polish). The
board was exported to STEP, Hammond's 1551G model placed on it, and every part
checked for overlapping volume against the box and against every other part.
**Nothing overlaps.** Smallest gaps to the box:

| Part | Gap | |
|---|---|---|
| `J204` | 0.35 mm | outside the north wall |
| `J101` | 0.50 mm | the SMA pass-through in the south wall |
| `D3` / `D4` / `D5` | 0.72 mm | |
| `Q2` | 0.84 mm | to the south wall. In plan its body is 0.52 mm from the MH2 screw boss; the 3D gap there is larger |
| `C3` | 0.90 mm | |
| `Q4` | 0.97 mm | to the MH1 screw boss (1.08 before Rev B moved it 0.54 mm east) |
| `J102` | 1.03 mm | under an internal standoff — see design-notes.md |
| `R10` | 1.55 mm | under the MH1 boss; 0.45 mm tall |

The pads of `C3` end 0.25 mm inside the rim's inner face. The part clears; a
heavy solder fillet on that pad end is the thing to keep small.

**Re-measured after the Rev B polish**, same method, on the same day. The
unchanged rows reproduce to the hundredth. `R6` (0.71 mm before) moved inside
the shield and is now 3.9 mm from the box; `J102` turned in place and keeps
its 1.03 mm under the standoff.

The same check reports `SW3`'s STEP model sitting 6.2 mm³ into the board. That
is the model's own seating offset; `SW3`'s footprint was not changed.

**`MH1` and `R10` are fine.** The #4 screws enter from the underside, so the head
is never near `R10`. `R10` is 1.55 mm from the box and 0.70 mm from the screw
shank (it moved beside the hole on 2026-12-17). The Ø3.2 holes are a clearance
fit for a #4 screw (2.85 mm); the `M3` in the footprint name is only a name.

**The lid is not modelled.** Hammond's lid STEP was not available, so the
underside cover's inner recess is unverified. `J102`'s pins stand 1.9 mm below the
board and are the only thing under it.

**The outline's north-east corner is off-square.** The north edge runs from
(131.390, 45.272) to (143.402, 45.298) and the east edge from (144.400, 46.298)
to (144.390, 166.272) — 0.026 mm and 0.010 mm out. Harmless; square it when the
outline is next touched.

---

## Parts

**`SW3` stands off ~246 V on a switch rated 50 mA @ 12 VDC.** On the board this
is fine — its contacts are 3.100 mm apart in copper. The open question is the
TL3301's *internal* dielectric strength across open contacts, which is a part
spec. There is no TL3301 datasheet in this repo, only a STEP model, so this is
**unverified**. Inherited from upstream REV04, not introduced by this port.

**`J204` / `J203` have no MPN.** Generic 2.54 mm headers, normally bought as a strip
and cut. A BOM export needs a distributor line for them.

**`D6`'s footprint is the nearest stock hand-solder one, not an exact match.**
`D_SOD-323_HandSoldering` — the stock library has no hand-solder SOD-323F. Its
pads cover the SOD-323F land and extend past it; chosen from the two land
patterns, not from the MM3Z18VB datasheet.

**The GND Via Stitching generator is gone (2026-12-19).** The user's hand edit of that day removed
the generator and all of its vias. The board's only GND vias are now the SWD-pad via at
(124.4, 108.4) and the five driver-stage return vias beside `Q3.2`, `Q4.2`, `C1.1`, `C2.1` and `C5.1`.
The B.Cu GND pour reaches F.Cu through those and the through-hole GND pins. Rebuild the generator in KiCad
(Poisson, 1.5 mm, 0.6/0.3) before fab. Keep it out of the `+3V3` and `PRI_CLAMP` copper, and re-check DRC afterwards.

**Refs for `D3`/`D4`/`D5` sit at the shield rim.** There is no closer free
spot; the rim rests on part of that text.

**`J102` has no creepage slot.** The plan called for a routed slot between its two
HV pads. Not done — the 5.08 mm Phoenix MKDSN part gives 2.480 mm pad-to-pad,
which is the documented fallback ("wider pad separation"). Adequate at 246 V.
Its schematic `BOM Comments` field may still say "Milled slot between pads",
which is stale.

---

## Verification gaps

**The rail voltage is approximate, not qualified.** ~261 V is derived from a
loaded divider measurement with an assumed 10 MΩ meter input, not read directly.
The result is sensitive to that assumption — the same 250 V reading at 1 MΩ
input would imply a 329 V rail. A proper HV probe would settle it. See
[bringup.md](bringup.md), Phase 4.

**Pulsing has never been exercised.** No injection tip was available during
bring-up. Suggested parts: Würth `744710603` inductor plus a `CONSMA013.062`
edge-mount SMA male — see [`hardware/injection_tips/`](../../injection_tips/).

**The trigger front-end is only half tested.** §5.3 passes on board #1: the
buffered path from the header through `R16` and `U2` to GP0 carries DC, slow
edges and short pulses. Everything entering through the **SMA** is untested, as
are the DC levels (§5.1) and the Schmitt trip points (§5.2).

**Rev B's trigger buffer has no hysteresis.** Rev A's `74LVC1G17` did not
reliably accept 1.8 V triggers: at 3.3 V its VT+ reaches ~1.84 V worst case
(Nexperia Table 8, 1.71 V max at 3.0 V, interpolated). Rev B uses the TI
`SN74LV1T34` instead — same SOT-23-5 pinout, VIH 1.39 V max at 3–3.3 V over
temperature (1.48 V at 3.6 V), input tolerant to 5.5 V — so 1.8, 3.3 and 5 V
triggers are all in spec. The cost is the Schmitt input: the datasheet requires
input edges of at most 20 ns/V (a 1.8 V edge must rise in ~36 ns). GPIO, FPGA,
function-generator and scope-trigger outputs meet that easily. RC-filtered or
slow analog-ish edges do not, and can make the output chatter. The Schmitt
sibling `SN74LV1T17` would fix this but was not stocked at DigiKey or Mouser
(2026-12-17). A TLV3501 comparator front-end (~$5.50) is the fallback if slow
edges turn out to matter. Fitting `R15` in place of `U2` does not help 1.8 V:
the RP2040's VIH is ~2.0 V at 3.3 V IOVDD.

**No shipped firmware reads GP0.** `cspico_simple.py`, `bringup.py` and
`chargetest.py` all ignore it, so the trigger does nothing on a board running
stock firmware.

**Phase 1's 0.87 mA supply draw was never explained.** The cross-check with
MicroPython running was not taken. Probably DMM burden voltage; unconfirmed.

---

## Upstream defects, not fixed here

**`cspico_simple.py` misreads `CHARGED`.** The net reaches two RP2040 pads —
GP18 (U1.24) and GP26/ADC0 (U1.31) — and the RP2040 resets every pad with its
pull-down enabled. Upstream configures GP18 only, leaving GP26's ~65 kΩ
pull-down on the net; two pull-downs against `R6`'s 22 kΩ pull-up divide it to
roughly 2 V, inside the indeterminate band (VIL 0.99 V, VIH 2.31 V). The failure
mode is a spurious "charged" at rest.

This port does not modify upstream firmware. `bringup.py` and `chargetest.py`
configure both pads and read `CHARGED` as a voltage rather than a logic level.
The defect did not manifest on board #1 under stock firmware.

---

## ERC

**0 errors.** `U1` pin 33 (`AGND`) is set to the symbol's `GND` alternate, which
is passive. The Pico symbol types both `GND` (pin 3) and `AGND` as power
outputs, and this board ties them, so ERC saw two outputs on one net. That used
to be a stored exclusion; the 10.99 nightly words the violation differently and
the exclusion stopped matching.

**0 warnings.** The embedded `C_Small` symbol was brought in line with the
stock `Device` library (a line width and a hidden field's position — no pin
changes), and a dangling 1.27 mm wire stub beside `Q1` was removed. The netlist
is identical before and after.

`tests/test_plugin_paths.py` fails on a machine without the `kicad-happy` plugin
installed. That does not concern the board.
