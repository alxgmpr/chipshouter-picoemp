# Rev-2026 design notes

Why this board is built the way it is. For measured results from a real board
see [bringup.md](bringup.md); for what is still wrong see
[open-issues.md](open-issues.md).

The authoritative reference for circuit topology is the upstream
[`SCH-PICOEMP-REV04.PDF`](../../SCH-PICOEMP-REV04.PDF). Where this document and
that PDF disagree, the PDF wins.

---

## What the board is

A KiCad 10 port and rework of the ChipShouter-PicoEMP REV04. Two copper layers,
1.6 mm thick, 52 footprints (45 SMD, 4 through-hole, 3 mounting holes),
52 schematic components across 64 nets. (The old north-west `MH3` was removed
2026-12-18; a new `MH3` went on the east edge 2026-12-20.)

It charges a 0.47 µF capacitor to roughly 250 V and dumps it through an IGBT
into an injection coil.

**Treat every `HV_*` net as live — except `HVPULSE` and `HVPWM`, which are ≤4 V
logic** despite the prefix, and are deliberately excluded from the `HV`
netclass. That class is exactly `HV_RAIL`, `HV_RTN`, `HV_RECT`, `HV_OUT`,
`HV_SENSE`, `HV_SENSE_LED`, `HV_GATE`, `HV_GATE_DRV`.

---

## Changes from upstream REV04

**Two genuine upstream bugs fixed:**

- **`R8` carried `R4`'s part data** — 75 Ω MPN, DigiKey PN and value on a part
  that is actually 2 k.
- **`C1` had no value.** Restored to 100 n.

**Corrections to the port itself:**

- All Altium metadata stripped; BOM fields normalised to `MPN` / `Manufacturer`
  / `DigiKey`.
- **Symbol classes corrected** — IGBT with its co-packed antiparallel diode,
  enhancement MOSFETs, non-Schottky rectifiers, a real Darlington opto, and a
  transformer symbol whose windings match this design's actual 1,4-primary /
  2,3-secondary grouping.
- **All header footprints moved from 1.00/1.27 mm to the correct 2.54 mm.**

**New in Rev-2026:**

- **A buffered trigger front-end** — `U2` SN74LV1T34 reduced-threshold buffer
  (74LVC1G17 Schmitt buffer on Rev A), `R16` 100 R
  series, `R14` 10 k pulldown, `C6` decoupling, `R15` 0 Ω bypass (DNP), and an
  optional SMA input at `J202`.
- **`J102` upgraded to a Phoenix `MKDSN 1,5/2-5,08`** — 5.08 mm pitch, for
  creepage across the HV calibration tap. Pin 1 (square pad, north) is
  `HV_SENSE` and pin 2 (south) is `HV_RTN`; the wire entry faces west, toward
  `SW3`. It was turned 180° on 2026-12-17 — the copper did not move, only the
  body and the pin numbers — and later the same day moved 0.5 mm east, to
  (133.100, 152.920), to keep its courtyard off `C3`'s. Silk names the two
  pins `SENSE` and `RTN`.
- **A different HV shield.** See below.

---

## The 1 mm isolation barrier

The value is **upstream's own design rule**, annotated on the REV04 schematic:

> `ISOLATION BARRIER, 400V MIN.  >1MM CLEARANCE PER 61010-1.`

Corroborated by measurement: pad geometry on the hi-pot-validated original board
gives ~1.002 mm across the barrier in routed copper.

Voltages, from primary sources — component ratings are headroom, not operating
points:

| | |
|---|---|
| HV capacitor charge | **~250 V**, from `firmware/micropython/cspico_simple.py` |
| Measured rail on board #1 | **~261 V** (loaded divider — see bringup.md) |
| Upstream barrier design rating | 400 V min |
| Hi-pot proof test | 1 kV |

**The barrier is enforced as a scoped DRC rule, not as netclass clearance.**
This is deliberate and easy to get wrong. As a plain netclass clearance, 1 mm
applies between any two nets touching the class, which makes 0603 parts
(0.70 mm between their own pads) and 0805 parts (0.80 mm) illegal on HV nets.
The `HV` class therefore carries 0.2 mm clearance / 0.5 mm track, and
[`picoemp-rev2026.kicad_dru`](../picoemp-rev2026.kicad_dru) scopes the barrier
correctly as HV-to-non-HV.

**`T1`/`T2` no longer need an exception.** Until Rev B the ATB322524 footprint
had TDK's land turned 90° (pads 0.55 × 1.0), which left 0.770 mm between
primary and secondary and needed per-part `.dru` exceptions. The footprint now
follows TDK's land pattern (datasheet p.3: 1.0 × 0.55 mm lands) lengthened
0.5 mm outward for the iron — pads 1.5 × 0.62 at (±1.75, ±0.91) — so the
primary↔secondary gap is 1.20 mm and the exceptions are gone.

**Exactly three parts cross the barrier** — `T1`, `T2` (transformers) and `Q1`
(optocoupler). Nothing on `HV_RTN` touches `GND`.

### Intra-HV spacing

A separate rule, `Intra-HV spacing at full rail voltage`, targets 0.8 mm and
reports **zero** violations.

Gaps below 0.4 mm do exist between other HV nets, but those pairs sit a few
volts apart rather than 250: `HV_SENSE` is ~1.5% below `HV_RAIL` across the
300 k / 20 M divider, and `HV_SENSE_LED` is one opto LED drop above `HV_RTN`.
That is why the rule is scoped to `HV_RTN` against `HV_SENSE`, `HV_RAIL` and
`HV_OUT`, and not to the class as a whole.

**Read the `.dru` before touching HV layout.** Every rule carries its reasoning,
its primary source, and a note on how it was confirmed to actually fire. Two
things from its header:

- **Rule order matters.** KiCad applies the *last* matching rule. Broad rules
  first, documented exceptions at the bottom.
- **An unknown function in a condition is not an error.** It parses, reports
  nothing, and silently never matches — so the rule looks present while
  enforcing nothing. Confirm any new rule fires by temporarily setting an absurd
  constraint and checking that violations naming it appear.

---

## Circuit topology worth knowing

**The HV sense chain is** `HV_RAIL → R2 (300K) → HV_SENSE → R1 (20M) → Q1 LED →
HV_RTN`.

`SW3` and `J102` are both in parallel across `HV_SENSE ↔ HV_RTN`, i.e. across `R1`
plus the opto LED. Pressing `SW3` shunts the LED — dropping `CHARGED` — and
discharges C3 through R2, with τ = 141 ms and a peak of 833 µA.

**`T1` and `T2` are two mirrored channels off one shared feed diode `D4`**, laid
out symmetrically about x = 124.4. The asymmetries are intentional: `T2` charges
C3 and needs bulk (`C5 ∥ C2` = 9.4 µF behind `R4` 75 R); `T1` only delivers gate
charge (`C1` 100 n behind `R3` 10 R).

**Everything runs off `+3V3` from the Pico's own regulator** (`U1.36`). `VBUS`
has exactly two nodes — `D1` and `U1.40` — and `VSYS` (`U1.39`) is unconnected.

**Input protection is one diode.** External power enters at `J201` (JST XH, pin 1
`VEXT_IN`, pin 2 `GND`) through `D1`, a series blocking SM4005PL-TP
(600 V / 1 A, anode to `VEXT_IN`). It gives full reverse-polarity blocking and
stops USB 5 V backfeeding out of `J201`. There is **no fuse, no TVS and no
overvoltage limit**, and because injection is on VBUS rather than VSYS, whatever
is on `J201` is presented directly to the USB connector's VBUS pin.

`R15` is the only DNP part. Everything else is populated.

---

## Board outline

**40.000 × 130.000 mm overall** (x 104.390 … 144.390, y 45.272 … 175.272), mirror-
symmetric about x = 124.390 since 2026-12-18, but
that is not one rectangle:

- **Body**: 40.010 × 125.000, y 45.272 … **170.272**. Anything mechanical —
  enclosure fit, edge clearance — registers to the body edge at y = 170.272, not
  to the overall extent.
- **SMA tab**, south: projects 5.000 mm below the body, 15.780 mm wide at the tip
  (x 116.500 … 132.280), tapering to 15.240 at the shoulder. Carries `J101`, the
  HV output.
- **The routed outline keeps its rounded corners** — the no-arc rule
  (2026-12-18) is for copper only. North corners are r = 1, south body corners
  r = 4. The north-west corner was r = 4 around `MH3` until that hole went
  (2026-12-18); the north-east corner's end points were off by up to 0.026 mm
  and were squared to x = 144.390, y = 45.272 at the same time.
- **USB access notch**, north: 12.000 mm wide × 13.928 mm deep
  (x 118.390 … 130.390, y 45.272 … 59.200), open to the north edge and centred on
  x = 124.390. It clears the Pico's USB connector — `U1`'s courtyard starts at
  y = 58.897, 0.3 mm south of the notch floor.

`J201`'s courtyard (x 124.245 … 136.755) reaches 6.1 mm across the notch void. The
connector body is east of the notch wall; what overhangs is the wire-exit
envelope, so battery leads and the USB cable share the same north-end space.

---

## The HV shield — Hammond 1551G, inverted

Upstream shields the HV end with the **top half of a 1551B**. This port cannot:
**`J102`'s Phoenix terminal block stands 9.97 mm above the board and a 1551B
half-shell gives 5.80 mm of clear height.** (Phoenix's 13.5 mm height includes
the 3.5 mm solder pins; earlier notes quoted 13.80 mm as body height, which came
from KiCad's stock MKDS model.) The creepage upgrade to the 5.08 mm Phoenix part and
the shield were never checked against each other upstream.

The replacement is the **1551G box, inverted, lid discarded**. The larger 1551
sizes are box + lid rather than two symmetric halves, so the box is far deeper
than any half-shell.

| | 1551B top half | **1551G box, inverted** |
|---|---|---|
| Outer | 50 × 25 × 15 | **50.000 × 35.000 × 17.000** |
| Interior clear height | 5.80 | **15.050** |
| Interior L × W | 47.4 × 21.6 | **44.73 × 29.73** |
| Screws | 2 × #2, 19.000 pitch | **2 × #4 × ½″, diagonal** |

Wall thickness is 2.635 mm. Shell centre is **(124.390, 145.272)**; on the board
that is x 106.890 … 141.890, y 120.272 … 170.272, south edge flush with the board
body.

**The screw pattern is a diagonal pair on 38.500 × 23.500 mm** — *not* the
43.88 × 28.88 the drawing appears to give, which is the outside extent of the
Ø5.00 boss recesses. Both the box's Ø2.50 bores and the lid's Ø3.50 holes sit at
(±19.25, ∓11.75).

**The lid is not waste.** Its holes are on the same diagonal, so the stack
screw → lid → PCB → box bore captures an underside cover on the same two screws.
`J102`'s pins are 3.50 mm long through a 1.6 mm board, so they stand 1.9 mm below
it — inside the lid's 3.05 mm recess, no trimming needed. The recess figure is
from an earlier measurement of Hammond's model and has not been re-checked.

**The box has two internal PCB standoffs.** Ø3.86 posts hanging from the roof to
**11.0 mm above the board**, at (136.140, 155.272) and (112.640, 135.272). `J102`
sits under the first with 1.03 mm to spare; nothing under the second is taller
than 2.4 mm. The 15.05 mm clear height does not apply under them — anything
placed there must stay below 11 mm.

> **Mounting-hole trap.** The re-axed Hammond model is in KiCad's 3D-model frame,
> where +Y runs opposite to board Y. The bores measure as model (−11.75, −19.25)
> and (+11.75, +19.25); mapping through the Y negation is what produces the board
> coordinates MH1 (136.140, 126.022) and MH2 (112.640, 164.522). Placing them
> from raw model coordinates puts them on the opposite diagonal, and **no
> rotation fixes a diagonal** — only a flip, so the box would screw on from the
> underside. MH3 (108.390, 49.272) was unrelated to the shield and was removed
> on 2026-12-18.
>
> The MH footprints are `MountingHole_3.2mm_M3`, sized for M3, not #4. Reconcile
> before ordering hardware.

Silk carries a full witness outline: a rounded rectangle from (107.14, 120.522)
to (141.64, 170.022) with 2.75 mm corners, matching the shield (it stays rounded
under the no-arc copper rule), plus a deliberate gap in the south
edge between x = 118.2 and x = 130.6 where `J101` passes through the wall.

Hammond's 3D models are gitignored — they are not under this project's licence.
[`tools/fetch_hammond_shield_model.py`](../tools/fetch_hammond_shield_model.py)
re-downloads and re-axes both.

---

## HV half re-route, 2026-12-17

Placement and routing pass on the HV half, ordered by current: the discharge
loop first, then the gate loop, charge path and sense chain. The HV half now has
no back-layer crossings. The only B.Cu signal copper is the `J101` shell
bridge (a polygon since the smoothing pass below).

**`T1`'s winding ends are reversed** (1↔4 and 2↔3). The schematic instance carries
`(mirror x)` and was not rewired. Reversing both windings leaves
V(2)−V(3) = n·(V(1)−V(4)) unchanged, so the circuit is identical; the winding
pairs also stay on the same footprint columns. What it buys: `HV_GATE_DRV` now
leaves `T1` on the inner column, directly above `Q2`'s gate, and `HV_RTN` on the
outer column above the emitter. The gate loop is two parallel lines
(x = 118.64 and 115.04), with `R7` in the drive line and `R8`/`D6` between them.
On the primary side the `Q3` drain drops straight to `T1.4` and `R3`/`C1` drop
straight to `T1.1`. The drain no longer passes under `R3`. `T2` is unchanged.
`tests/test_netlist_connectivity.py` expects the reversed ends.

**Discharge loop as polygons.** `HV_OUT` (`Q2` tab → `J101` shell) is on F.Cu and
B.Cu, stitched by four 0.8/0.4 vias below the tab. `HV_RTN` (`Q2` emitter → `C3`,
and on to `J102`) is on F.Cu and B.Cu. The B.Cu polygon runs under `Q2` and `C3`
as a return plane, stitched by nine vias. `HV_RAIL` (`C3` → `J101` centre pin) is
on F.Cu only, because both of its pads are F-only. The filler applies the
`.dru` clearances (0.8 mm RTN↔OUT/RAIL/SENSE, 1.0 mm barrier).
`Q2`, `C3` and `J101` did not move.

**Smoothing pass, same day.** Every zone outline has 45° chamfers in place of its
90° corners, and the loop funnels into `J101` are true 45° tapers matched to the pad
widths. The GND pour's outline now follows the board edge, so its bottom corners
are chamfered too. The B.Cu `HV_OUT` polygon continues past the vias and covers
both `J101` shell pads, running under the F.Cu centre pin and `C3`'s `HV_RAIL`
pad. It replaces the single 1 mm B.Cu bridge track, which was removed. Both
remaining track T-joins (the `HV_RTN` trunk at y = 139.31 and the `HV_SENSE` trunk at
y = 152.02) and the `PRI_CLAMP` fork above `Q1` had 1 mm teardrop-style fillet arcs; since
2026-12-18 they are 45° chamfer flares.

**Return trunk on the axis.** `HV_RTN` is one straight 1.0 mm line at
x = 124.4 from `Q1.2` to `C3`. It passes through `SW3`'s `HV_RTN` pads and runs
between `R1`'s pads (≥1.07 mm to each). `T2.3` and `J102.1` join it on straight
horizontals.

**Sense chain east of the trunk.** `R1` lies across the trunk, so
`HV_SENSE_LED` drops straight from `Q1.1`. `SW3` (126.64, 149.235), `R2`
(135.15, 146.45) and `J102` follow. `J102` keeps x = 133.1 and moved 3.76 mm
south (pin 1 at y = 161.76, in line with `C3`'s `HV_RTN` pad). It is still under
the (136.14, 155.27) standoff, with its entry still facing east.

**Charge path.** `T2.2` → `D2` (135.64, 142.7, anode under `T2.2`) → `R2.1` is one
vertical line. `HV_RAIL` continues down x = 138.2 and along y = 167.04 into
`C3`.

**Silk.** The `DISCHARGE` label sits under `SW3` at (125.0, 154.6). A second
`DISCHARGE` label, at (133.1, 161.75), would have sat on `J102`'s pad and was
removed. The `SENSE`/`RTN` labels moved with `J102`'s pins.

The scripts are `tools/layout/hv2_route.py` and `hv2_silk.py` (gitignored, one-shot).

---

## Rev B polish, 2026-12-17

Layout and naming pass on top of the rework below. Netlist unchanged except
`J102`'s pin order.

**Designators were renumbered by board position** (west→east, north→south),
LEDs took the `LED` prefix, and connectors were sectioned by side: `J1xx` HV,
`J2xx` logic. `Q1`/`Q2`, `U1`/`U2`, `SW3` and everything not listed kept their
names. Notes dated before 2026-12-17, and `bringup.md`, use the old names.

| Old | New | | Old | New | | Old | New |
|---|---|---|---|---|---|---|---|
| `J1` | `J101` HV out SMA | | `Q3` | `Q4` | | `R5` | `R10` |
| `J4` | `J102` HV sense block | | `Q4` | `Q3` | | `R10` | `R5` |
| `J2` | `J201` power in | | `T1` | `T2` | | `R9` | `R8` |
| `J3` | `J202` trigger SMA | | `T2` | `T1` | | `R12` | `R13` |
| `J6` | `J203` 1x07 header | | `C1` | `C5` | | `R13` | `R12` |
| `J5` | `J204` 1x05 header | | `C5` | `C1` | | `R14` | `R16` |
| `D3` | `D4` | | `D6` | `LED1` | | `R15` | `R14` |
| `D4` | `D5` | | `D9` | `LED2` | | `R16` | `R15` |
| `D5` | `D3` | | `D8` | `LED3` | | `SW1` | `SW2` (ARM) |
| `D7` | `D6` | | | | | `SW2` | `SW1` (PULSE) |

**`J102` turned so its wire entry faces east**, away from `SW3`. The symbol
is now pin 1 = `HV_RTN`, pin 2 = `HV_SENSE`; the copper did not move. The
body is still under the shield standoff at (136.14, 155.27) with 1.03 mm to
spare, and the entry face is 2.1 mm from the shield's inner wall — wire it
with the shield off.

**Footprints for the iron.** `Q3`/`Q4` use `picoemp:SOT-23_HandSolder_Compact`
(pads 1.5 × 0.7, shorter than stock `SOT-23_Handsoldering`). `D2` is stock
`D_SMA` instead of `D_SMA_Handsoldering`. `T1`/`T2` follow TDK's land (see
the isolation section). `Q1`, the SMA pads and the header pin-1 pads are
rounded rectangles.

**`J204` has a pin legend** on the top silk: `PLS` (`HVPULSE` in), `3V3`,
`CHG` (`CHARGED` out), `PWM` (`HVPWM` in), `GND`. Pin order changed
2026-12-18; see below.

---

## Layout rework, 2026-12-17

Same circuit, same netlist apart from the three fiducials. What moved and why:

**Stock hand-solder footprints.** Every 0603/0805/2010/2512/2220 passive, the
0603 LEDs, `D6`, `U2` and the Pico are now KiCad's own
`…_HandSolder` / `…_Handsoldering` variants. `D6` uses `D_SOD-323_HandSoldering`
because the stock library has no hand-solder SOD-323F; its pads cover the
SOD-323F land and extend past it. `U1` is `RaspberryPi_Pico_SMD_HandSolder`,
which has no pads for the Pico's underside test points and adds four NPTH
holes under the USB connector — `TRIG_IN` on B.Cu runs at y = 60.15, between
those holes and the board notch. What stays project-local: `D_SOD-123FL`
(`D1`, `D3`–`D5`), `SOP-6_LDA111`, `ATB322524`, the TL3301 switch, the Linx
SMA and the Phoenix block.

**`Q2` is `TO-252-2`, turned 180°** — tab south, feeding `J101`'s west shell pad
directly (2.5 mm of 1.0 mm track), legs north. The emitter reaches `C3`'s
`HV_RTN` pad along y = 160.2, under the body, 0.86 mm from the tab. `Q2` sits
at x = 119.190 because its body has to clear the MH2 screw boss.

**`C3` is 1.27 mm off `J101`'s centre pin** (was 2.51). It cannot be on the axis:
its `HV_RTN` pad has to stay 0.8 mm from `Q2`'s `HV_OUT` tab, and `Q2` cannot
go further west.

**Symmetry about x = 124.390.** `D3`/`D5` at ±6.35 and `D4` on the axis, all at
y = 123.8. `Q3`/`Q4` at ±10.25, y = 130.6, rotated 180° from each other so
each drain faces its own transformer (`T1` west, `T2` east). `R5` and `R10`
stand vertical at ±9.21. `R6`, the `CHARGED` pull-up, stands vertical at
(119.1, 127.0) inside the shield beside `R5`; Rev A had it at the rim.
The `PULSE` (`SW1`, x 108.7) and `ARM` (`SW2`, x 140.08) buttons share one
axis at y = 100.527, either side of the Pico. `Q1` is on the axis (124.400 — it shares
`J204`'s 2.54 mm grid, 0.010 off), and `R1` is on `Q1` pin 1's x.
`CHARGED` runs under `D4` between its pads on the way to `Q1` pin 5.

**GND is a pour, not tracks.** The `MCU GND Pour` zone now extends south over
the driver stage: to y = 136.7 either side of `Q1`, and to y = 128.3 (the
bottom of `Q1`'s logic-side pads) between x = 119.6 and 129.2. It stays 1.6 mm
or more from every HV pad; the 1 mm barrier rule still governs. No GND track
is left anywhere on the board. Five GND vias sit beside pads the pour reaches
only through a neck (`U2` pin 3, and four in the driver stage).

**Stitching is a KiCad Via Stitching generator** — one `via_stitch` group on
GND, Poisson layout, 1.5 mm pitch, 0.6/0.3 vias, outline (104.69, 45.57) to
(144.09, 136.4) since 2026-12-18 (was 128.0). The group was lost in the
2026-12-18 logic re-route, regenerated by `tools/layout/stitch_gen.py`, and then
rebuilt by KiCad itself the same day (611 vias, less the 100 later removed under
the `+3V3`/`PRI_CLAMP` zones — see the 2026-12-18 section below).

**No track arcs (2026-12-18, supersedes the fillet pass).** Every track
corner is a straight 45° segment. The board outline and the shield witness
silk stay rounded. 90° track arcs became chords
(a chamfer), 45° arcs became the sharp corner at their tangent intersection.
The only 90° track corners left are inside pads. Teardrops are straight
(`td_curve_segcount` 0).

**Trigger buffer cluster** (`U2`, `C6`, `R14`–`R16`) is re-laid on a grid:
`U2` pin 4, `R15`, `R16` and `J203` pin 1 share x = 111.0. `+3V3` reaches `U2`
from a via at (117.4, 61.3).

**LEDs are one column on the east strip** (2026-12-18), resistor inboard at
x = 137.67 and LED outboard at x = 141.08: `LED1`/`R11` HIGH VOLT at y = 78.2,
`LED2`/`R12` CHARGING at 83.7, `LED3`/`R13` STATUS at 89.2. Each row has its
designators above and its label below. `ARM_SW` runs down x = 137.80 between
the resistor pads. `HV_DET_LED` (U1 pad 9) and `STATUS_LED` (pad 10) come from
the Pico's west pin row and must cross under the module to `R11`/`R13`; those two
nets were left unrouted for a hand route. The 12 stitch
vias that clashed with the new pads and silk were dropped from the generator; the
vacated west strip keeps whatever stitching it already had.

**Fiducials `FID1`–`FID3` are gone** from schematic and board — the board is
hand-assembled.

**Silk** is Obel Mono ExtraBold throughout (`(face "Obel Mono ExtraBold")`;
the font must be installed, it is not embedded). Designators are 0.8 mm,
horizontal, centred on their part; mirrored parts carry mirrored designators.
The title block is horizontal, south-west of the Pico. KiCad reports one
`line_width` warning for the title block's thin strokes; that is accepted.
A `(render_cache …)` is keyed on text and angle only, so after changing a font
or size by script, strip the caches (`tools/layout/strip_cache.py`) before the
next save or the old glyphs stay.

**The board file is in the 20261031 format** (current nightly). Footprints
carry a `(transform …)` and child coordinates are local.

The scripts that did this are in `tools/layout/` (gitignored): `rt.py`
(routing helpers), `hv_relayout.py`, `north_relayout.py`, `tidy.py`,
`q2_shift.py`, `silk_pass.py`, `stitch_gen.py`, `render.py`. They were applied
in that order and are not meant to be run again on the saved board, except
`silk_pass.py`, `stitch_gen.py` and `render.py`, which are re-runnable.

---

## GPIO remap and logic re-route, 2026-12-18

Each logic net now leaves the Pico pad that faces its part, so the logic half
routes on F.Cu only, with no vias and no crossings.

| Net | Was | Is | Pad | Goes to |
|---|---|---|---|---|
| `HV_DET_LED` | GP6 | **GP28** | `U1.34` | `R11`/`LED1`, east |
| `CHARGE_LED` | GP27 | GP27 | `U1.32` | `R12`/`LED2`, east |
| `STATUS_LED` | GP7 | **GP22** | `U1.29` | `R13`/`LED3`, east |
| `ARM_SW` | GP28 | **GP20** | `U1.26` | `SW2`, east, same y |
| `PULSE_SW` | GP11 | GP11 | `U1.15` | `SW1`, west, same y |
| `HVPWM` | GP20 | **GP16** | `U1.21` | `J204.4` |
| `HVPULSE` | GP14 | GP14 | `U1.19` | `J204.1` |
| `CHARGED` | GP18 + GP26 | GP18 + GP26 | `U1.24`, `U1.31` | `J204.3` |

GP6 and GP7 (`U1.9`, `U1.10`) are now no-connects. Firmware (`firmware/c/picoemp.c`
and every MicroPython script, the board #1 ones included) uses the new numbers, so
**Rev A board #1 needs the old numbers** (6/7/20/28) if it is ever run again.
The no-HV test now forbids the literals 16 and 14.

**`J204` is `HVPULSE`, `+3V3`, `CHARGED`, `HVPWM`, `GND`** (pins 1–5), so each pin
sits over its load: pin 1 straight down to `D3`, pin 3 straight down to `Q1` pin 5
between `D4`'s pads, pin 2 to `D4`/`R6`, pin 4 to `D5`.

Routes under the module: `+3V3` tees off the `C6`→`U1.36` diagonal at x = 120.3 and
runs south between `U1.20` and the SWCLK pad; `CHARGED` runs from `U1.31` down
x = 125.66, between the module's GND and SWDIO pads, and `U1.24` joins it with a 45°
entry. `TRIG_IN` is the only logic net left on B.Cu.

---

## Trigger SMA west, polygons and stitching, 2026-12-18

**`MH3` is gone** (schematic and board, with its `#PWR03` GND symbol). Two
mounting holes remain, both on the shield (`MH1`, `MH2`).

**`J202` (trigger SMA) moved to the north-west edge** at (111.0, 45.272), same
rotation; it was at (137.4, 45.272) east of the notch. x = 111.0 is the column of
`R16.1` and `J203.1`, so `TRIG_IN` is the pad, a 0.6/0.3 via at (111.0, 51.75) and
one straight B.Cu line down to `J203.1`. It is 0.38 mm west of the mirror image of
the old position (111.38), to keep that line straight. The `.kicad_dru` edge-SMA
rule names `J202` by reference and still applies.

**Zones are plain 90° outlines; KiCad smooths the corners.** Every copper zone
(GND pour, `+3V3`, `PRI_CLAMP`, `HV_RTN` F/B, `HV_OUT` F/B, `HV_RAIL`) is a union
of axis-aligned rectangles with `(smoothing chamfer) (radius 1)`, so corner
treatment is set in one place per zone. KiCad's zone smoothing rounds only
**convex** corners; inside corners (the `HV_RTN` T-joins, the `+3V3` arm) stay
square in the fill.

- **`+3V3` is a pour** under the Pico: from `U2.5`/`C6.1` along y = 56.2, down
  between the module's west pads and USB holes, widening to x 117.0 … 124.9 under
  the module (west of `CHARGED`), with an arm to `U1.36`, a neck between
  `HVPULSE` and the SWCLK pad, and a block over `J204.2`. Beyond `J204.2` the rail
  is plain 0.5 mm track to `D4.2` and `R6.2`.
- **`PRI_CLAMP`** is a bar under `Q1` from `R3.2` to `R4.2` (y 129.0 … 130.4);
  `D4.1` drops into it on a 0.4 mm track between `Q1`'s pads 4 and 5.
- **`HV_RTN`** is one F.Cu zone: the x = 124.4 trunk, the `T2.3` bar, the `T1.3`
  → `R8.1` → `D6.2` branch, the `Q2` emitter block, the band under `Q2`'s gate
  (0.8 mm above the tab) and the `C3.1` block with an arm to `J102.1`. No
  `HV_RTN` tracks are left.

All non-GND zones connect pads solid, through-hole included (`J204.2`,
`J102.1`); with reliefs, `J204.2` was left unconnected and `J102.1` starved.
The GND pour keeps `thru_hole_only`. The `CHARGED` junction blob was removed.

**Stitching.** GND: the user rebuilt the generator in KiCad (611 vias); the
100 that fell inside the `+3V3` and `PRI_CLAMP` areas were removed from the
board and the group. One free GND via at (124.4, 108.4), beside the module's
SWD GND pad, ties the small F.Cu GND island between the `+3V3` neck and
`CHARGED`. HV: the `HV_RTN` and `HV_OUT` F/B overlaps carry a regular 1.1 mm grid
of 0.8/0.4 vias wherever a via fits wholly inside both fills and 0.3 mm clear of
every pad: 15 on `HV_RTN` and 4 on `HV_OUT`, plus the two `J101` shell vias that
end tracks.

Scripts (gitignored, in `tools/layout/`): `trig_west.py`, `zones_rect.py`
(`--with shapely`; supersedes `polyize.py`), `hv_stitch.py` (replaces its own vias
on a rerun).

---

## HV return-path pass, 2026-12-19

Starting point: the user's hand edit of 2026-12-19. Signal nets, `+3V3`, `PRI_CLAMP` and
`HV_RTN` went back to tracks, `J201` moved to (138.64, 54.65), and the GND Via
Stitching generator was removed (the board had 4 vias left). Two `HV_OUT`
rectangles (F under `Q2`'s tab, B under `J101`) had no via between them, so DRC
reported `J101`'s east shell pad and the B rectangle as unconnected.

Each loop by current:

- **Discharge loop** (`C3` → `J101` centre → coil → shell → `Q2` C–E → `C3`), the
  only HV loop with real pulse current. Its return had become one 1 mm F.Cu
  track from the emitter to `C3.1`. F.Cu can't be wider there: the band between `Q2`'s gate
  pad and its tab is 2 mm, and 0.8 mm of it is RTN↔OUT clearance. Restored from
  `cc306e0`: the F.Cu `HV_RTN` block (emitter → band → `C3.1` → `J102.1`), the B.Cu
  `HV_RTN` plane under `Q2` and `C3`, the B.Cu `HV_OUT` plane under `J101`'s centre
  pin and `C3`'s rail pad (the coil current returns directly under the
  F.Cu rail), and the F.Cu `HV_RAIL` funnel into `J101`. `HV_RTN` and `HV_OUT` are
  tied F↔B by `hv_stitch.py` (14 + 6 vias, 0.8/0.4). `J101`'s east F.Cu shell pad
  has its 1 mm stub and via back. The user's own F.Cu `HV_OUT` zone and
  `HV_RTN` tracks were kept. The new zones are priority 5.
- **Primary loops** (`C1`/`C2`/`C5` → `T1`/`T2` primary → `Q3`/`Q4` → GND). On F.Cu alone,
  `Q4`'s source reached `C2`/`C5` GND by a 20–22 mm detour around the `Q3_GATE`
  and `T1_PRI_A` tracks (5–7 mm straight), and `Q3` → `C1` took 9.5 mm (5.5 mm straight).
  One 0.6/0.3 GND via now sits beside each of `Q3.2`, `Q4.2`, `C1.1` and `C2.1`,
  so these loops close on the solid B.Cu pour directly under them. `C5.1` shares
  `C2`'s via, 2.2 mm away, because every spot beside `C5.1` is under silk.
- **Gate loop** (`T1.2` → `R7` → `Q2` gate, return emitter → `D6` → `R8` → `T1.3`),
  unchanged: two parallel lines about 2.5 mm apart over about 17 mm. The pitch is set by `D6`,
  `T1` and `Q2`'s pins, and `R7` (10 Ω) dominates the loop's L/R.
- **Charge loop** (`T2` sec → `D2` → `C3`, return via `SW3` and the trunk to `T2.3`),
  unchanged. Its area (about 14 × 28 mm) is set by placement, with the sense chain
  inside it; it carries mA-level flyback current.

**GND stitching rebuilt the same day** with `stitch_gen.py` and `stitch_drc_loop.py`:
397 vias in the Via Stitching group, with the 74 that fell under front silk left out. One
`HV_OUT` via at (117.85, 169.6) was removed for the same reason, so 6 remain under
`Q2`'s tab.

Scripts (gitignored, `tools/layout/`): `hv_return.py` (zones from `cc306e0`,
`--j101-stub`), `hv_stitch.py`, `drv_return_vias.py`. All three are idempotent.
Refill between them with `kicad-cli pcb drc --refill-zones --save-board`.

---

## East mounting hole MH3, 2026-12-20

With only the two shield screws (`MH1`, `MH2`, both south) the north ~75 mm,
which carries the USB plug, `J201` leads and the `J202` cable, had no support.
**`MH3`** (`MountingHole_3.2mm_M3`, NPTH, no pad) sits at **(141.0, 70.0)**,
between `D1` and `LED1`, east of `U1`: 3.39 mm to the east edge, 1.6 mm
courtyard gap to `U1`, more than 3 mm to any non-GND copper so an M3 head
(Ø5.5) lands on masked GND pour only. Eight stitching vias within 3 mm were
dropped and added to the generator's excluded positions, so a KiCad "Rebuild
generators" will not put them back. It reuses the `MH3` designator; notes
before 2026-12-20 mean the removed north-west hole at (108.39, 49.27).

## Cautions

**Do not trust the as-received board's imported footprints.** At least one —
`SamacSys:SOP254P952X470-6N`, the optocoupler — has pads whose rotation fuses
them into two solid copper bars, shorting pins 1-2-3 and 4-5-6 together. The
*routed copper geometry* on that board is still a valid reference, because that
is what was hi-pot tested. The *footprint definitions* are not. Render anything
you take from it before believing it (`kicad-cli fp export svg`).

**`T1`/`T2` pin-1 dot must match `BUILD-DRAWING-REV04.PDF`.** Upstream reversed
this on the original prototype and got a wrong-polarity spike.

**Keep the trigger path short** — `J203.1 → R16 → U2 → GP0` — and away from the HV
section.

**Beware "Update Footprints from Library."** It wiped DNP attributes on this
project once (commit `3b90f5e`). Afterwards, check that `R15` is still DNP and
that `Q1` still has six pads.

**Beware "Annotate Schematic" with reset.** It renumbers sequentially and
destroys correspondence with the PCB — it once put 38 components on the wrong
designator here. Footprint `(path "/uuid")` back-references are the only thing
that survives it and the only reliable way to repair it. Note that
`kicad-cli pcb drc --schematic-parity` reported 0 issues throughout that
episode; it is not a safety net for this failure mode.

**Teardrops are materialized zone objects** — `(zone ... (attr (teardrop ...)))`,
141 of the board's 142 zones. The `(teardrops ... (enabled ...))` block inside
each pad is only the regeneration parameters; setting `enabled no` does not
remove existing teardrop copper.

**`kicad-cli pcb drc` run on a copy outside this directory reports nonsense** —
`${KIPRJMOD}` stops resolving, the `picoemp` footprint library goes missing, and
edge-clearance results change. Always run it in place.

---

## Settled — don't re-derive these

- **`Q2` has no centre-lead pad.** The footprint is the stock `TO-252-2`: gate
  and emitter legs 4.56 mm apart, collector on the tab only. The DPAK's centre
  lead is cropped at the body and was never a connection. (Until 2026-12-17 the
  footprint was `TO-252-3_TabPin2`, whose 1.080 mm leg spacing an older note
  once misread as a 0.080 mm DRC failure.)
- **`LDA111` pad 3 parity.** The symbol has five pins and the footprint six pads,
  because pin 3's lead physically exists while being electrically NC. Do not
  delete the pad — that would leave a lead unsoldered.
- **`SW3`'s height is not a problem.** `lib/models/TL3301AF160QJ.STEP` gives
  4.64 mm against the shield's 15.05 mm cavity.
- **`HV_GATE` no longer passes MH2.** With `Q2` turned 180° the gate leg is the
  north-east one; the gate run comes down the west side at x = 111.9 and
  crosses to it along y = 156.4, 0.9 mm below `SW3`'s pads.
- **MH1/MH2's old 32.000 mm spacing was never a shield dimension.** It was
  40.010 minus two 4.000 mm corner insets; upstream REV04's fab drill has the
  identical pattern.
- **The two 1.27 mm longitudinal slots are gone.** They were inherited from
  REV04, where they received the 1551B top half's wall lip and locating posts.
  The 1551G has a dead flat rim, so they received nothing, and their centres
  matched neither shell. No copper crossed either one.
