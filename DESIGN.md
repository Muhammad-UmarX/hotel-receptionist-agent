# Grand Hotel Hong Kong: Front Desk PMS Design Direction

## Design Read

Reading this as: `Property Management System (PMS) and Front Desk Operations Console` for `hotel receptionists, duty managers, and guests`, in a `Victoria Harbour heritage ledger` style, dial `ENERGY 2 / RHYTHM 2 / MOTION 1`.

## Dials & Liveliness Levers

- **ENERGY: 2 (Balanced)**
  Calm, authoritative hospitality workspace designed for extended shift work without visual fatigue.
- **RHYTHM: 2 (Consistent with purposeful structural variation)**
  Each workspace view uses the composition its data requires rather than repeating one card grid:
  1. **Shift Status Strip**: Interactive operational counters that filter the active ledger when clicked.
  2. **Room Inventory**: Spatial floor-and-status cards with direct housekeeping state controls.
  3. **Reservations Ledger**: Chronological tabular ledger on desktop that reflows into labeled field cards on narrow viewports.
  4. **Rate & Stay Calculator**: Two-column workbench pairing stay criteria on the left with itemized HKD rate quotes on the right.
  5. **Property Policies & Directory**: Asymmetric two-column reference layout pairing operational schedules with a quick front-desk directory.
- **MOTION: 1 (Functional state transitions only)**
  Hover and focus states plus the slide-over assistant drawer. Zero endless pulse loops, floating animations, or decorative motion. All transitions respect `prefers-reduced-motion: reduce`.
- **Focal Point**: The active workspace header and its primary operational filter strip anchor the screen.
- **One Deliberate Accent**: Burnished Brass (`#7A5411` light / `#E0B84E` dark) marks only the active navigation tab, brand monogram, and human-in-the-loop confirmation boundary.
- **Identity Motif**: Double-rule ledger headers and tabular-numeral rate/reference badges inspired by classic Hong Kong grand hotel registration folios.

## Color System (WCAG AA Verified)

 capped at 3 core operational hues + 1 accent over a warm stone neutral base, with a functional Day Shift (Light) default and Night Audit (Dark) toggle.

### Day Shift (Light Theme Default)
- **Neutral Canvas**: Warm Alabaster `#F6F3EC`, Crisp Folio Surface `#FFFFFF`, Recessed Stone `#EDE8DF`
- **Text Hierarchy**: Deep Ink `#141C24` (15.52:1 on canvas), Slate Secondary `#3E4C59` (7.95:1), Muted Label `#52606D` (5.29:1 on recessed stone)
- **Control Borders**: `#647485` (4.33:1 non-text contrast)
- **Core 1 (Harbour Navy)**: `#1B365D` text/fill on `#E6EEF8` tint (10.36:1) for primary actions and occupied/in-house status
- **Core 2 (Verdigris Green)**: `#0F5132` text on `#E3F5EC` tint (8.26:1) for available clean rooms and check-in actions
- **Core 3 (Housekeeping & Alert)**: Terracotta `#842029` on `#FCE8E8` (8.04:1) for dirty/cancelled states; Amber `#664D03` on `#FEF3C7` (7.18:1) for rooms in cleaning
- **Deliberate Accent (Burnished Brass)**: `#7A5411` (6.77:1 on surface)

### Night Audit (Dark Theme)
- **Neutral Canvas**: Deep Harbour Slate `#0F141A`, Elevated Folio `#171F28`, Recessed Slate `#202B37`
- **Text Hierarchy**: Warm Ivory `#F3EFEA` (14.52:1 on surface), Silver Secondary `#B8C4D0` (8.10:1), Muted Label `#9BA9B8` (5.99:1 on recessed slate)
- **Control Borders**: `#748596` (4.38:1 non-text contrast)
- **Core 1 (Harbour Blue)**: `#93C5FD` on `#132847` (8.19:1)
- **Core 2 (Verdigris Mint)**: `#6EE7B7` on `#0D2E22` (9.63:1)
- **Core 3 (Housekeeping & Alert)**: Coral `#FCA5A5` on `#3B1419` (8.51:1); Amber `#FCD34D` on `#36240B` (10.30:1)
- **Deliberate Accent (Burnished Brass)**: `#E0B84E` (8.82:1 on surface, 9.81:1 with `#0F141A` dark text)

## Typography

- **Display & Section Headings (`--font-family-display`)**: `'Newsreader'`, Georgia, serif. Evokes printed hospitality ledgers and distinguishes section titles from dense UI controls.
- **Interface & Copy (`--font-family-sans`)**: `'Plus Jakarta Sans'`, system sans-serif. High x-height for scannable guest names, form labels, and assistant messages.
- **Folio Codes & Currency (`--font-family-mono`)**: `'JetBrains Mono'`, monospace with `tabular-nums`. Aligns booking references (`BK-...`), room numbers, dates, and HKD currency totals vertically.

## Written Reasons for Major Decisions (R-31)

- **Why this color palette?** Warm alabaster paper and harbour navy prevent eye strain under bright lobby lighting, while the Night Audit dark theme supports low-light evening shifts with verified WCAG AA contrast.
- **Why this layout?** A persistent shift-summary strip paired with task-specific views lets staff filter inventory in one click while keeping the AI assistant drawer side-by-side.
- **Why this typography?** Editorial serif headings establish hospitality character, humanist sans keeps dense controls legible, and tabular monospace aligns booking codes and HKD figures.
- **Why this spacing?** A compact 4px/8px/16px/24px scale maximizes visible rooms and reservations above the fold while enforcing 44x44px minimum touch targets.
- **Why vary components across views?** Rooms are managed spatially as individual units, reservations are audited chronologically in a table, rate quotes require a side-by-side form and breakdown workbench, and policies are read as a two-column reference directory.
- **Why use minimal stroke SVGs instead of emojis?** Geometric 16px icons paired with visible text labels provide unambiguous operational affordances without decorative emoji noise.

