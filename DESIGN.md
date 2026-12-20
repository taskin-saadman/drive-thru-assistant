---
version: alpha
name: Mcdonalds
description: |
  McDonald's Australia presents a bold, energetic, and appetite-driven design
  system rooted in quick service restaurant pragmatism. The visual language
  balances vibrant brand colours with generous whitespace and high-contrast
  typography to guide users through menu discovery and ordering flows. The
  aesthetic is modern yet familiar, leveraging the iconic golden arches identity
  (#FFBC0D) as a confident accent against crisp neutrals. Hero imagery
  dominates, food photography takes visual precedence, and interactive elements
  use strong geometric styling—particularly pill-shaped buttons and sharp-edged
  cards—to reinforce speed and decisiveness. The design prioritizes clarity and
  task completion (search, order, locate) over decoration.
source:
  url: "https://www.mcdonalds.com/au/en-au.html"
  pagesAnalyzed: 1
  extractedAt: 2026-12-20
  tokensMeasured: true
colors:
  primary: "#FFFFFF"
  accent: "#FFBC0D"
  on-primary: "#292929"
  ink: "#000000"
  body: "#292929"
  muted: "#FFFFFF"
  hairline: "#7C7C7C"
  accent-1: "#C08B00"
typography:
  display:
    fontFamily: Speedee
    fontSize: 54px
    fontWeight: 700
    lineHeight: 1.04
    letterSpacing: -0.15px
  heading-md:
    fontFamily: Speedee
    fontSize: 36px
    fontWeight: 700
    lineHeight: 1.11
    letterSpacing: -0.15px
  heading-sm:
    fontFamily: Speedee
    fontSize: 28px
    fontWeight: 700
    lineHeight: 0.86
    letterSpacing: -0.15px
  heading-xs:
    fontFamily: Speedee
    fontSize: 16px
    fontWeight: 700
    lineHeight: 1.25
    letterSpacing: 0px
  body-md:
    fontFamily: Speedee
    fontSize: 16px
    fontWeight: 400
    lineHeight: 1.5
    letterSpacing: -0.15px
  body-md-tight:
    fontFamily: Speedee
    fontSize: 16px
    fontWeight: 400
    lineHeight: 1.43
    letterSpacing: -0.15px
  body-md-2:
    fontFamily: Speedee
    fontSize: 16px
    fontWeight: 400
    lineHeight: 1.38
    letterSpacing: -0.15px
  body-md-3:
    fontFamily: Speedee
    fontSize: 16px
    fontWeight: 400
    lineHeight: 1.19
    letterSpacing: -0.15px
  body-md-4:
    fontFamily: Speedee
    fontSize: 16px
    fontWeight: 400
    lineHeight: 1
    letterSpacing: -0.15px
  body-md-strong:
    fontFamily: Speedee
    fontSize: 16px
    fontWeight: 700
    lineHeight: 1.5
    letterSpacing: -0.15px
  button-md:
    fontFamily: Speedee
    fontSize: 16px
    fontWeight: 400
    lineHeight: 1.5
    letterSpacing: 0px
  button-md-strong:
    fontFamily: Speedee
    fontSize: 16px
    fontWeight: 700
    lineHeight: 1.25
    letterSpacing: -0.15px
rounded:
  none: 0px
  full: 9999px
spacing:
  xxs: 4px
  xs: 8px
  sm: 12px
  md: 16px
  lg: 20px
  xl: 24px
  xxl: 28px
  xxxl: 32px
  section: 40px
  band: 48px
borderWidths:
  thin: 1px
elevationStrategy: color-blocking
themes:
  derived: dark   # the other theme is the site's measured palette
  light:
    bg: "#FFFFFF"
    surface: "#F7F7F7"
    surfaceRaised: "#EDEDED"
    text: "#000000"
    textMuted: "#292929"
    border: "#7C7C7C"
    accent: "#BA8700"
    accentFg: "#000000"
    focusRing: "#FFBC0D"
    elevation: shadow
  dark:
    bg: "#15120A"
    surface: "#232019"
    surfaceRaised: "#2F2C25"
    text: "#FFFCF5"
    textMuted: "#A6A39C"
    border: "#3A3831"
    accent: "#FFBC0D"
    accentFg: "#0B0B0C"
    focusRing: "#FFBC0D"
    elevation: "border+surface"
components:
  button-filled:
    typography: "{typography.heading-xs}"
    textColor: "{colors.body}"
    border: "1px solid {colors.accent-1}"
    height: 40px
    padding: "8px 16px 8px 16px"
    rounded: 48px
    backgroundColor: "{colors.accent}"
  button-outline:
    typography: "{typography.heading-xs}"
    textColor: "{colors.body}"
    border: "1px solid {colors.hairline}"
    height: 48px
    padding: "11px 16px 11px 16px"
    rounded: 48px
    backgroundColor: "{colors.primary}"
  button-outline-2:
    typography: "{typography.heading-xs}"
    textColor: "{colors.ink}"
    border: "1px solid {colors.hairline}"
    height: 48px
    padding: "11px 16px 11px 16px"
    rounded: 48px
    backgroundColor: "{colors.primary}"
  button-text:
    typography: "{typography.heading-xs}"
    textColor: "{colors.body}"
    height: 52px
    padding: "16px 44px 16px 16px"
  button-text-sm:
    typography: "{typography.body-md}"
    textColor: "{colors.body}"
    height: 26px
  navigation:
    typography: "{typography.body-md}"
    textColor: "{colors.body}"
    height: 40px
    backgroundColor: "{colors.on-primary}"
  footer:
    typography: "{typography.body-md}"
    textColor: "{colors.body}"
  link:
    typography: "{typography.body-md}"
    textColor: "{colors.body}"
    rounded: 12px
  link-sm:
    typography: "{typography.body-md}"
    textColor: "{colors.muted}"
states:
  other-hover:
    target: other
    state: hover
    textColor: transparent
    borderColor: "{colors.body}"
    borderWidth: 1px
    rounded: 24px
    backgroundColor: transparent
  button-hover:
    target: button
    state: hover
    opacity: 1
  link-hover:
    target: link
    state: hover
    textDecoration: none
  link-active:
    target: link
    state: active
    textDecoration: underline
  button-active:
    target: button
    state: active
    transform: "scale(0.96)"
  button-focus-visible:
    target: button
    state: focus-visible
    backgroundColor: "rgb(255, 204, 73)"
  other-focus-visible:
    target: other
    state: focus-visible
    borderColor: "{colors.ink}"
    borderWidth: 3px
    rounded: 4px
  other-focus:
    target: other
    state: focus
    textDecoration: none
  input-hover:
    target: input
    state: hover
    boxShadow: "rgb(249, 249, 249) 0px 0px 0px 30px inset"
  link-focus-visible:
    target: link
    state: focus-visible
    backgroundColor: "rgb(255, 204, 73)"
  input-focus:
    target: input
    state: focus
    boxShadow: none
    borderColor: "{colors.body}"
    borderWidth: 2px
  other-active:
    target: other
    state: active
    transform: "scale(0.95)"
    borderColor: "{colors.hairline}"
    borderWidth: 1px
    backgroundColor: "rgba(41, 41, 41, 0.06)"
  button-focus:
    target: button
    state: focus
    borderColor: "{colors.body}"
    borderWidth: 0.125rem
breakpoints:
  - width: 375
    containerWidth: 359
    gridColumns: 2
    navLinksVisible: 0
    menuToggleVisible: true
    headingPx: 36
    bodyPx: 14
    sectionPaddingX: 0
  - width: 768
    containerWidth: 752
    gridColumns: 4
    navLinksVisible: 0
    menuToggleVisible: true
    headingPx: 36
    bodyPx: 14
    sectionPaddingX: 0
  - width: 1024
    containerWidth: 1000
    gridColumns: 6
    navLinksVisible: 36
    menuToggleVisible: true
    headingPx: 54
    bodyPx: 16
    sectionPaddingX: 0
  - width: 1280
    containerWidth: 1194
    gridColumns: 6
    navLinksVisible: 38
    menuToggleVisible: true
    headingPx: 54
    bodyPx: 16
    sectionPaddingX: 0
  - width: 1440
    containerWidth: 1194
    gridColumns: 7
    navLinksVisible: 39
    menuToggleVisible: true
    headingPx: 54
    bodyPx: 16
    sectionPaddingX: 0
coverage:
  statesFound: 61
  gradientsFound: 0
  rolesUnassigned: 1
  archetypesUnnamed: 0
  archetypesDetected: 0
  responsiveMeasured: true
  stylesheetsBlocked: false
  semanticRampDeclared: false
---

# Design System Inspired by McDonald's Australia

## 1. Visual Theme & Atmosphere

McDonald's Australia presents a bold, energetic, and appetite-driven design system rooted in quick service restaurant pragmatism. The visual language balances vibrant brand colours with generous whitespace and high-contrast typography to guide users through menu discovery and ordering flows. The aesthetic is modern yet familiar, leveraging the iconic golden arches identity (`{colors.accent}` — `#FFBC0D`) as a confident accent against crisp neutrals. Hero imagery dominates, food photography takes visual precedence, and interactive elements use strong geometric styling—particularly pill-shaped buttons and sharp-edged cards—to reinforce speed and decisiveness. The design prioritizes clarity and task completion (search, order, locate) over decoration.

**Key Characteristics:**
- Iconic golden accent (`{colors.accent}` — `#FFBC0D`) paired with black text and white surfaces
- Bold, oversized display typography with tight letter-spacing
- Pill-shaped primary CTAs; sharp-edged secondary surfaces
- Food imagery as the primary visual driver
- High contrast for accessibility and scannability
- Minimal shadow usage; depth from colour and layout alone

## 2. Color Palette & Roles

### Primary
- **Brand Accent** (`{colors.accent}` — `#FFBC0D`): The defining McDonald's golden yellow, used for primary CTA buttons, brand highlights, and hero accents. Immediately recognizable and action-oriented.
- **Primary White** (`{colors.primary}` — `#FFFFFF`): Core neutral for backgrounds, card fills, and text on dark surfaces. Establishes lightness and clarity.

### Accent Colors
- **Decorative Bronze** (`{colors.accent-1}` — `#C08B00`): Supporting accent with no assigned semantic role; appears in minor UI embellishments and hover states. Treat as supplementary to the primary golden accent.

### Interactive
- **Ink / On-Dark** (`{colors.on-primary}` — `#292929`): Primary text colour on white surfaces and brand backgrounds; labels and button copy. Slightly softened black for legibility.

### Neutral Scale
- **Ink / Heading** (`{colors.ink}` — `#000000`): Pure black reserved for display headings and high-impact primary text to maximize contrast.
- **Hairline / Divider** (`{colors.hairline}` — `#7C7C7C`): Mid-tone grey for 1px borders, dividers, and secondary UI lines. Creates visual separation without harshness.

### Surface & Borders
- **White Canvas** (`{colors.primary}` — `#FFFFFF`): Default surface for cards, overlays, and content blocks.
- **Dark Header** (`{colors.on-primary}` — `#292929`): Navigation bar and footer background, ensuring strong framing of page structure.

## 3. Typography Rules

### Font Family
**Speedee** (primary): A branded, geometric sans-serif optimized for QSR environments. Single-family system with no secondary fallback; all roles use Speedee at varying weights and sizes.

Fallback stack: `'Speedee', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif`

### Hierarchy

| Role | Font | Size | Weight | Line Height | Letter Spacing | Notes |
|---|---|---|---|---|---|---|
| Display | Speedee | 54px | 700 | 1.04 | −0.15px | Hero headings; maximum visual impact |
| Heading Large | Speedee | 36px | 700 | 1.11 | −0.15px | Section titles; "Explore our menu" style |
| Heading Small | Speedee | 28px | 700 | 0.86 | −0.15px | Subsection headers; compact impact |
| Heading XSmall | Speedee | 16px | 700 | 1.25 | 0px | Category labels; nav-level headings |
| Body Default | Speedee | 16px | 400 | 1.5 | −0.15px | Primary body copy; default reading text |
| Body Tight | Speedee | 16px | 400 | 1.43 | −0.15px | Compact body variant; reduced leading |
| Body Extra Tight | Speedee | 16px | 400 | 1.19 | −0.15px | Minimal-height body; dense layouts |
| Body Solid | Speedee | 16px | 400 | 1.0 | −0.15px | Single-line or inline body text |
| Body Strong | Speedee | 16px | 700 | 1.5 | −0.15px | Emphasized body copy; strong callouts |
| Button Default | Speedee | 16px | 400 | 1.5 | 0px | Secondary/outline button labels |
| Button Strong | Speedee | 16px | 700 | 1.25 | −0.15px | Primary button labels; filled CTAs |

### Principles
- **Tight letter-spacing**: Nearly all roles apply −0.15px tracking to increase density and urgency, except headings (XSmall) and button alternates which use 0px for neutral spacing.
- **Weight contrast**: Only two weights (400 regular, 700 bold) create a stark hierarchy; no mid-weights.
- **Display leading**: Headings intentionally compress line-height (1.04–1.11) for punchy, contained impact.
- **Single font**: Speedee at all levels reinforces brand consistency and speed; no serif/sans mixing.

## 4. Component Stylings

### Buttons

#### Primary / Filled
- **Background**: `{colors.accent}` (`#FFBC0D`)
- **Text Color**: `{colors.on-primary}` (`#292929`)
- **Padding**: `{spacing.xs}` 16px (`8px 16px`)
- **Height**: 40px
- **Border**: 1px solid `{colors.accent-1}` (`#C08B00`)
- **Border Radius**: `{rounded.full}` (48px pill)
- **Font**: `{typography.button-md-strong}` (16px, weight 700, line-height 1.25)
- **Hover**: Background `#FFCC49` (lighter gold); opacity 1.0
- **Active**: Transform scale(0.96); background `#FFCC49`
- **Focus-Visible**: Background `#FFCC49`; outline `#000000` solid 2px; transform scale(0.96)

#### Secondary / Outline
- **Background**: `{colors.primary}` (`#FFFFFF`)
- **Text Color**: `{colors.on-primary}` (`#292929`)
- **Padding**: 11px 16px
- **Height**: 48px
- **Border**: 1px solid `{colors.hairline}` (`#7C7C7C`)
- **Border Radius**: `{rounded.full}` (48px pill)
- **Font**: `{typography.button-md-strong}` (16px, weight 700, line-height 1.25)
- **Hover**: Background `#F4F4F4`; border `#292929` 1px; opacity 1.0
- **Active**: Transform scale(0.96); background `#F4F4F4`
- **Focus-Visible**: Background `#F4F4F4`; outline `#000000` solid 2px; border `#292929` 1px

#### Text / Link Button
- **Background**: Transparent
- **Text Color**: `{colors.on-primary}` (`#292929`)
- **Padding**: 16px 44px 16px 16px
- **Height**: 52px
- **Border**: None (0px)
- **Border Radius**: 0px
- **Font**: `{typography.button-md-strong}` (16px, weight 700, line-height 1.25)
- **Hover**: Text-decoration underline; opacity 1.0
- **Active**: Transform scale(0.96)
- **Focus-Visible**: Text-decoration none; border `{colors.on-primary}` (`#292929`) 2px

#### Text Small
- **Background**: Transparent
- **Text Color**: `{colors.on-primary}` (`#292929`)
- **Padding**: 0px
- **Height**: 26px
- **Border**: None (0px)
- **Border Radius**: 0px
- **Font**: `{typography.button-md}` (16px, weight 400, line-height 1.5)
- **Hover**: Opacity 1.0
- **Active**: Transform scale(0.96)

### Cards & Containers

#### Hero Card (Info Overlay)
- **Background**: `{colors.primary}` (`#FFFFFF`)
- **Border Radius**: 0px
- **Padding**: `{spacing.md}` (16px)
- **Text Color**: `{colors.on-primary}` (`#292929`)
- **Typography**: `{typography.heading-md}` (36px, 700) for titles; `{typography.body-md}` (16px, 400) for copy
- **Border**: None (0px)
- **Hover**: Box-shadow none (depth via layout only)

#### Menu Category Card (Product Link)
- **Background**: `{colors.primary}` (`#FFFFFF`)
- **Border Radius**: 12px
- **Padding**: None; image-driven
- **Text Color**: `{colors.on-primary}` (`#292929`)
- **Typography**: `{typography.heading-xs}` (16px, 700) for labels
- **Border**: None (0px)
- **Hover**: Background light grey `rgba(41, 41, 41, 0.05)`; border-radius 4px; opacity 1.0

#### Content Section Container
- **Background**: `{colors.primary}` (`#FFFFFF`)
- **Border Radius**: 0px
- **Padding**: `{spacing.band}` (48px) vertical; 0px horizontal
- **Text Color**: `{colors.ink}` (`#000000`) for headings; `{colors.on-primary}` (`#292929`) for body
- **Border**: None (0px)

### Inputs & Forms

#### Text Input
- **Background**: `{colors.primary}` (`#FFFFFF`)
- **Text Color**: `{colors.on-primary}` (`#292929`)
- **Border**: 1px solid `{colors.hairline}` (`#7C7C7C`)
- **Border Radius**: 4px
- **Padding**: 12px 16px
- **Font**: `{typography.body-md}` (16px, 400, line-height 1.5)
- **Hover**: Box-shadow `rgb(249, 249, 249) 0px 0px 0px 30px inset`; opacity 1.0
- **Focus**: Border `#292929` 2px; box-shadow `#292929` 0px 0.0625rem 0px 0px; outline none

### Navigation

#### Header Navigation Bar
- **Background**: `{colors.on-primary}` (`#292929`)
- **Height**: 40px (desktop)
- **Text Color**: `{colors.primary}` (`#FFFFFF`)
- **Typography**: `{typography.body-md}` (16px, 400, line-height 1.5)
- **Font**: Speedee
- **Border**: 0px
- **Padding**: 0px
- **Logo**: McDonald's golden arches (`{colors.accent}` — `#FFBC0D`)
- **Menu Toggle**: Visible at breakpoints below 1024px

#### Navigation Links (Horizontal)
- **Text Color**: `{colors.primary}` (`#FFFFFF`)
- **Font**: `{typography.body-md}` (16px, 400)
- **Hover**: Background `{colors.accent}` (`#FFBC0D`); text-decoration none
- **Active**: Text-decoration underline; transform scale(0.96)
- **Focus-Visible**: Text-decoration underline; outline `#000000` solid 2px

#### Footer Navigation
- **Background**: `{colors.primary}` (`#FFFFFF`)
- **Text Color**: `{colors.on-primary}` (`#292929`)
- **Typography**: `{typography.body-md}` (16px, 400, line-height 1.5)
- **Height**: 688px (observed); multi-section layout
- **Border**: 0px
- **Padding**: 0px
- **Link Hover**: Background `{colors.accent}` (`#FFBC0D`); text-decoration none

## 5. Layout Principles

### Spacing System
Base unit: `{spacing.xs}` (8px). All spacing derives from this incremental scale to maintain rhythm and consistency.

**Scale in use:**
- `{spacing.xxs}` = 4px — micro spacing (icon padding, tight gaps)
- `{spacing.xs}` = 8px — compact elements (button internal padding)
- `{spacing.sm}` = 12px — small gaps (between inline elements)
- `{spacing.md}` = 16px — standard spacing (card padding, section gaps)
- `{spacing.lg}` = 20px — generous spacing (feature block gaps)
- `{spacing.xl}` = 24px — large spacing (component separation)
- `{spacing.xxl}` = 28px — extra-large spacing
- `{spacing.xxxl}` = 32px — maximum internal spacing
- `{spacing.section}` = 40px — section breaks
- `{spacing.band}` = 48px — major section padding (top/bottom)

### Grid & Container
- **Maximum width**: 1194px (observed at 1280px+ viewports); centered on canvas
- **Column count**: 6 columns at 1024px+; 4 columns at 768px; 2 columns at 375px
- **Horizontal padding**: 0px (content bleeds to edges; inner padding handled per component)
- **Content column**: 1194px (max), 1000px (1024px), 752px (768px), 359px (375px)
- **Section layout**: Full-width bands with centred inner containers; hero images span viewport width

### Whitespace Philosophy
Whitespace is used strategically to separate content types (hero → menu categories → bundles) and to prevent cognitive overload. Cards and sections are generously padded (`{spacing.band}` — 48px) top/bottom to create breathing room. Text blocks use line-height ≥ 1.4 to aid scannability. Horizontal padding within containers is minimal (gutters built into grid), emphasizing vertical rhythm.

### Border Radius Scale
- `{rounded.none}` = 0px — applied to cards, buttons, overlays, images, modals (except modals use full)
- `{rounded.full}` = 9999px — applied to pill-shaped primary buttons and modal overlays

**Component roles:**
- Buttons: `{rounded.full}` (48px effective pill)
- Cards: `{rounded.none}` (sharp edges)
- Menu category cards: 12px (observed; sits between sharp and pill)
- Overlays: `{rounded.none}` (sharp)
- Input focus rings: 4px
- Modals: `{rounded.full}` (pill/circle effect)

### Border Widths
- **Thin**: 1px — used on buttons (secondary outline), input borders, dividers, and hairlines
- **Medium**: 1.5px — observed on button hover states for increased visual weight
- **Thick**: 2px — applied to focus-visible outlines on inputs and interactive elements; also focus rings

## 6. Depth & Elevation

McDonald's Australia uses **color-blocking** for depth rather than layered shadows. No multi-tier shadow system is present; instead, depth is achieved through surface colour contrast (white content on dark headers, golden accents on white, etc.) and layout positioning.

### Shadow Philosophy
The site employs **flat design principles**. No significant box-shadows are applied to establish hierarchy. Where shadows do appear in interaction states (e.g., input focus), they are minimal (`0px 0.0625rem 0px 0px` inset highlights) and serve functional feedback rather than spatial depth.

### Opacity Levels
- **Full** (1.0) — Default state for all elements
- **Reduced** (0.5) — Applied to inactive/disabled states; creates visual deprioritization

### Z-index / Layering
- **Base** (z-index: auto) — Page content, default stacking
- **Sticky** (z-index: 999) — Fixed navigation and persistent UI elements
- **Modal Overlay 1** (z-index: 1000) — Lightbox and overlay containers
- **Modal Overlay 2** (z-index: 1001) — Secondary modal stacking (e.g., nested dialogs)
- **Top Modal** (z-index: 2000) — Highest-priority modals, notifications, toast alerts

## 7. Do's and Don'ts

### Do
- **Use `{colors.accent}` (`#FFBC0D`) for primary CTAs** — the golden yellow is the most recognizable brand signal; deploy it on "Order Now," "Explore more," and primary actions.
- **Pair text with high contrast** — always use `{colors.ink}` (`#000000`) or `{colors.on-primary}` (`#292929`) on `{colors.primary}` (`#FFFFFF`) for readability; ensure WCAG AA compliance.
- **Apply pill-shaped buttons (`{rounded.full}`) for primary actions** — this morphology telegraphs decisiveness and matches McDonald's brand buttons across all touchpoints.
- **Use generous vertical spacing** — apply `{spacing.band}` (48px) between major content sections to establish clear visual hierarchy and prevent fatigue.
- **Leverage food imagery as the primary visual** — McDonal's strength is appetite appeal; photography should dominate over illustration or abstraction.
- **Stack typography at exactly two weights (400, 700)** — maintain clarity and avoid visual confusion; avoid medium or semi-bold weights.
- **Keep borders minimal and sharp (`{rounded.none}`)** — cards and containers should have 0px radius unless explicitly a CTA button.

### Don't
- **Don't apply shadows to establish depth** — the system is flat; use colour and layout separation instead.
- **Don't use `{colors.accent-1}` (`#C08B00`) as a primary semantic colour** — it has no assigned role and should appear sparingly as decorative accent only.
- **Don't soften button corners below 24px** — only primary CTAs use pill-shaped (`{rounded.full}`); secondary and tertiary buttons respect sharp edges.
- **Don't exceed two weight levels in body copy** — bold and regular only; this enforces hierarchy discipline.
- **Don't use `{colors.hairline}` (`#7C7C7C`) for body text** — always render copy in `{colors.on-primary}` (`#292929`) or `{colors.ink}` (`#000000`) to maintain legibility.
- **Don't use decorative gradients or meshes** — the system is built on solid colours and typography; no animated backgrounds or multi-colour blends.
- **Don't hide the navigation toggle on mobile** — it appears at all breakpoints; always provide access to the full menu (Menu, What's New, Value, etc.).

## 8. Responsive Behavior

### Breakpoints

| Breakpoint | Viewport Width | Content Width | Grid Columns | Nav Links Visible | Menu Toggle | Display Size | Body Size | Section Padding |
|---|---|---|---|---|---|---|---|---|
| Mobile Small | 375px | 359px | 2 | 0 | Yes | 36px | 14px | 0px |
| Tablet | 768px | 752px | 4 | 0 | Yes | 36px | 14px | 0px |
| Desktop | 1024px | 1000px | 6 | 36 | Yes | 54px | 16px | 0px |
| Desktop Large | 1280px | 1194px | 6 | 38 | Yes | 54px | 16px | 0px |
| Desktop XL | 1440px | 1194px | 7 | 39 | Yes | 54px | 16px | 0px |

**Key transitions:**
- **375px → 768px**: Body text remains 14px; display heading holds 36px. Grid shifts from 2 to 4 columns.
- **768px → 1024px**: Display scaling up to 54px; body to 16px. Navigation link visibility increases. Grid expands to 6 columns.
- **1024px → 1280px**: Content width increases to max (1194px). Column count stabilizes at 6–7.
- **Menu toggle**: Present at all breakpoints; hidden nav links appear in hamburger menu below 1024px.

### Touch Targets
- **Minimum height for buttons**: 40px (primary/filled); 48px (secondary/outline)
- **Minimum width for buttons**: 112–130px (depending on variant)
- **Link/touch area**: 48px × 48px minimum (observed on interactive regions)
- **Tap spacing**: `{spacing.sm}` (12px) minimum between adjacent touch targets

### Collapsing Strategy
- **Hero carousel**: Full-width image band at all breakpoints; overlay card repositions to left at 1024px+, stacks centered below 768px.
- **Navigation**: Horizontal links in header at 1024px+; collapse to hamburger menu icon (Menu toggle) below.
- **Menu category grid**: 2 items per row at 375px; 4 items at 768px; 5–6 items at 1024px+.
- **Text scaling**: Display heading shrinks from 54px (desktop) to 36px (mobile); body scales from 16px to 14px.
- **Section padding**: Remains 0px horizontal at all widths (bleeds); vertical padding (`{spacing.band}` — 48px) is maintained.

## 9. Agent Prompt Guide

### Quick Color Reference
- **Primary CTA**: Brand Accent (`{colors.accent}` — `#FFBC0D`) — use for all filled primary buttons, hero highlights, and key actions
- **Background**: Primary White (`{colors.primary}` — `#FFFFFF`) — card and section backgrounds
- **Heading Text**: Ink (`{colors.ink}` — `#000000`) — maximum contrast display headings
- **Body Text**: On Primary (`{colors.on-primary}` — `#292929`) — standard paragraph copy
- **Dividers / Borders**: Hairline (`{colors.hairline}` — `#7C7C7C`) — 1px rules and subtle separators
- **Navigation Bar**: On Primary (`{colors.on-primary}` — `#292929`) — dark header background
- **Decorative**: Accent 1 (`{colors.accent-1}` — `#C08B00`) — supplementary accents only; no semantic role

### Iteration Guide
1. **All primary buttons must use `{colors.accent}` background + `{rounded.full}` border radius** — this is the brand's decisive visual signature.
2. **Typography hierarchy uses ONLY Speedee font at two weights: 400 (regular) and 700 (bold)** — no medium or other weights; maintain clarity.
3. **Negative letter-spacing (−0.15px) applies to all roles except headings (XSmall) and button alternates** — this tightens density and reinforces urgency.
4. **Apply `{spacing.band}` (48px) between major content sections** — vertically; horizontally maintain 0px padding (bleeds to edges).
5. **Pill-shaped buttons (`{rounded.full}` / 48px effective radius) are reserved for primary CTAs only** — secondary and tertiary buttons use sharp corners or minimal radius.
6. **Depth is achieved via colour contrast, not shadows** — no multi-layer box-shadows; flat design throughout.
7. **Menu toggle is always visible**, even on desktop; horizontal navigation links collapse at breakpoints below 1024px.
8. **Food imagery is the dominant visual element** — place high-quality product photography above illustration or graphic design; support with minimal text overlay.
9. **Minimum touch target size is 40px height (primary buttons); 48px for secondary** — ensure mobile tap-friendliness.
10. **On interaction (hover/active), apply subtle visual feedback**: buttons scale(0.96) and change background colour; links underline or highlight with `{colors.accent}`; inputs show border thickening and inset shadows.

## 10. Known Gaps

- **No semantic color ramp**: The site does not declare error, success, warning, or info states. No red, green, or blue semantic colors are exposed; design an error/success palette if needed for form validation.
- **No dark mode**: The extraction analysed the light theme only. No dark-mode derivation is included; if dark-mode support is required, it must be designed separately.
- **No shadow hierarchy**: The system uses flat design; no multi-level box-shadow ladder exists. Depth is entirely colour-based.
- **No gradient or decorative meshes**: All surfaces are solid colours. No animated backgrounds, glassmorphism, or multi-colour blends observed.
- **Limited interaction state data**: Hover, active, and focus-visible states are recorded for buttons, links, and inputs only. Other interactive elements (tabs, dropdowns, toggles) were not present in the analysed page or lack explicit state styles.
- **One colour without assigned role**: `{colors.accent-1}` (`#C08B00`) appears in measurements but has no semantic job; treat as decorative only.
- **No authentication surfaces**: The site's login/account pages were not analysed; design patterns for authenticated states are not documented.
- **Limited elevation detail**: Only `sticky` and `modal` z-index layers are defined; intermediate layering (tooltips, popovers, etc.) is not explicitly scoped.
- **Font fallback not measured**: Only Speedee is confirmed; true fallback stack behaviour under load is untested.
- **Breakpoint transitions**: The table shows five measured widths; intermediate sizes (e.g., 500px, 900px) are not explicitly defined; assume linear interpolation or use measured adjacent breakpoints as anchors.
