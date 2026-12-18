# Changes from upstream REV04

> **Written at rev A, designators updated to Rev B (2026-12-17).** The Phoenix
> terminal block is `J102`, the trigger SMA `J202`, and headers `P1`–`P3` became
> `J204` and `J203`; [docs/design-notes.md](docs/design-notes.md) has the full map.
> The block stands 9.97 mm above the board; the 13.80 mm quoted below includes
> its solder pins. The fiducials were removed. [docs/design-notes.md](docs/design-notes.md)
> is current.

CC BY-SA 3.0 requires that modifications be indicated. This is the list, against
[newaetech/chipshouter-picoemp](https://github.com/newaetech/chipshouter-picoemp)
hardware revision REV04.

The electrical design is essentially upstream's. The charge voltage is still
~250 V from a 0.47 µF capacitor dumped through an IGBT, the HV sense chain and
the isolation topology are unchanged, and the firmware is untouched. What changed
is the CAD, the part selection, and the mechanical fit.

## Ported

- Altium → **KiCad 10**. Two copper layers, 1.6 mm, 40.010 × 130.000 mm overall
  (body 40.010 × 125.000 plus a 15.780 mm SMA tab).
- All Altium metadata stripped; BOM fields normalised to `MPN` / `Manufacturer` /
  `DigiKey`.
- Designators restored to upstream's scheme at rev A (`D6`/`D8`/`D9`, `P1`–`P3`,
  `J1` = SMA) so upstream's build drawing and BOM notes still applied. Rev B
  renumbered by board position instead; see design-notes.md.

## Corrected

- **R8's part data.** It carried R4's 75 Ω MPN, DigiKey PN and value while being
  a 2 k part — a genuine upstream schematic bug.
- **C1's missing value** restored to 100 n.
- **Symbol classes**: IGBT with its co-packed antiparallel diode, enhancement
  MOSFETs, non-Schottky rectifiers, a real Darlington opto, and a transformer
  symbol whose windings match the actual 1,4-primary / 2,3-secondary grouping.
- **All five header footprints** moved from 1.00/1.27 mm to the correct 2.54 mm.

## Added

- **Trigger front end**: `U2` SN74LV1T34 reduced-threshold buffer (accepts
  1.8, 3.3 and 5 V triggers), `R16` 100 Ω series,
  `R14` 10 k pulldown, `C6` decoupling, `R15` 0 Ω bypass (DNP), and `J202`, a
  second SMA for the trigger input.
- **A pytest design-rule harness** and a documented `.kicad_dru` with
  the HV isolation barrier, HV-to-edge, and intra-HV rules — each carrying its
  reasoning, its source, and a note on how it was confirmed to actually fire.
- Fiducials, and a silkscreen witness mark for the shield footprint.

## Part changes

| Ref | Upstream REV04 | Rev-2026 | Why |
|---|---|---|---|
| J102 | BG306-02 | **Phoenix MKDSN 1,5/2-5,08** | BG306's 2.07 mm pad gap failed IEC 60664-1 creepage; the MKDSN is 630 V at II/2 |
| J101, J202 | Amphenol 132289 | **TE/Linx CONSMA020.062-G** | 500 V RMS published rating; the Amphenol has none, and J101 carries the 250 V output |
| C3 | 0.47 µF 630 V | **Murata GR355DD7LQ474KW01K** | plain 2220 chip, X7T, 2.0 mm tall |
| Shield | Hammond 1551B top half | **Hammond 1551G box, inverted** | J102 is 13.8 mm tall and a 1551B half-shell gives 5.80 mm of clear height |

## Mechanical

The shield is the substantive mechanical change. Upstream uses the **top half of
a 1551B** as a see-through cover over the HV end. That cannot work here: the
creepage upgrade to a 5.08 mm terminal block made J102 13.80 mm tall against the
1551B's 5.80 mm cavity, and the two decisions were never checked against each
other.

The replacement is the **1551G box used inverted, lid discarded** — the larger
1551 sizes are box + lid rather than two symmetric halves, so the box is far
deeper. Interior 44.73 × 29.73 × **15.050 mm**. Its screws are a **diagonal pair
on 38.500 × 23.500 mm**, not the 43.88 × 28.88 the drawing appears to give —
that figure is the outside extent of the Ø5.00 boss recesses. `MH1` and `MH2`
were moved onto those axes from the board corners, where the box would have
buried them.

The discarded lid is not waste: its two Ø3.50 holes sit on the same diagonal, so
the stack **screw → lid → PCB → box bore** captures an underside cover on the
same two screws.

Upstream's rule that anything under the shield must be below 5 mm still holds and
is now enforceable — every part in the HV section has been probed against the
box geometry.

## Not changed

Firmware, the charge voltage, the HV topology, the isolation barrier value
(upstream's own 400 V / >1 mm per IEC 61010-1), and the discharge behaviour.
