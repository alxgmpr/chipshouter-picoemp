# Fabrication outputs

Generated from `picoemp-rev2026.kicad_pcb` / `.kicad_sch` at the current
`main` HEAD, **2026-12-20**, with KiCad nightly (10.99) `kicad-cli`.

These outputs use the **2026-12-17 Rev B designators** — `J101` HV-out SMA,
`J102` HV terminal block, `J201` power, `J202` trigger SMA, `J203`/`J204` the
7- and 5-pin headers, `LED1`–`LED3`. Anything with `J1`–`J6`, `D7`–`D9` or
`P1`/`P2`/`P3` predates that rename; the map is in
[`../docs/design-notes.md`](../docs/design-notes.md).

| File | What |
|---|---|
| `gerbers/` | 9 fab layers + PTH/NPTH Excellon drill and drill maps, plus the `.gbrjob` |
| `picoemp-rev2026-gerbers.zip` | the same, zipped for upload |
| `bom.csv` | 31 lines, 46 placed parts, with MPN / Manufacturer / DigiKey and a DNP column |
| `positions.csv` | 48 entries — 46 parts + 2 mounting holes (MH3 removed) |
| `netlist.ipc` | IPC-D-356 netlist for bare-board electrical test |

## ⚠️ Before ordering

- **`R15` is DNP** — a 0 Ω bypass across the trigger buffer. The `DNP` column in
  `bom.csv` flags it. Fitting it puts the unbuffered trigger node straight onto
  GP0.
- **Review the gerbers in KiCad's Gerber Viewer, including the drill file,
  before you order.** Nobody has fabbed from *these* files yet; board #1 was
  built from an earlier, different layout.
- **Read [`../docs/open-issues.md`](../docs/open-issues.md) first.** It lists
  what no automated check covers. The shield fit was re-checked in 3D on 2026-12-17
  after the Rev B polish and nothing overlaps; the tightest part is `J204`
  at 0.35 mm.
- **Silk is an outline font (Obel Mono ExtraBold).** The gerbers carry it as
  polygons, so the fab needs nothing; KiCad needs the font installed to show
  or re-plot it correctly.
- **574 vias**, all 0.6/0.3 mm (GND stitching plus HV_RTN and signal vias). No fiducials.
- **`J203` and `J204` have no MPN.** Generic 2.54 mm headers, cut from a strip.

## Regenerating

Run from `hardware/rev2026/`. `kicad-cli` must run **in place** — `${KIPRJMOD}`
stops resolving elsewhere and the footprint library goes missing.

```bash
KC=/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli
rm -rf production/gerbers && mkdir -p production/gerbers
$KC pcb export gerbers --layers F.Cu,B.Cu,F.Mask,B.Mask,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,Edge.Cuts --output production/gerbers/ picoemp-rev2026.kicad_pcb
$KC pcb export drill --format excellon --excellon-separate-th --generate-map --map-format gerberx2 --output production/gerbers/ picoemp-rev2026.kicad_pcb
$KC pcb export pos --format csv --units mm --side both --use-drill-file-origin --output production/positions.csv picoemp-rev2026.kicad_pcb
$KC sch export bom --fields 'Reference,Value,Footprint,MPN,Manufacturer,DigiKey,${DNP},${QUANTITY}' --labels 'Refs,Value,Footprint,MPN,Manufacturer,DigiKey,DNP,Qty' --group-by Value,Footprint,MPN --output production/bom.csv picoemp-rev2026.kicad_sch
$KC pcb export ipcd356 --output production/netlist.ipc picoemp-rev2026.kicad_pcb
(cd production && rm -f picoemp-rev2026-gerbers.zip && zip -qj picoemp-rev2026-gerbers.zip gerbers/*)
```

## Not generated here

- **JLCPCB-format BOM/CPL with an `LCSC Part #` column** come from the
  Fabrication Toolkit KiCad plugin, not `kicad-cli`. Its settings are in
  [`../fabrication-toolkit-options.json`](../fabrication-toolkit-options.json).
  Run it from the KiCad GUI if you want JLCPCB assembly.
- **`bom/ibom.html`**, the interactive HTML BOM, comes from the
  InteractiveHtmlBom plugin and is gitignored as a regenerable artifact.
  Regenerate it after any designator change — the copy that used to sit in this
  repo predated Rev B and showed the old `P1`/`P2`/`P3` names.
