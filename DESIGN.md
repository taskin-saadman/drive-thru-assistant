---
version: 0.1.0
name: drive-thru-assistant
description: |
  Design system for the voice-only drive-thru ordering screen. Bold,
  high-contrast and flat: a warm golden accent against crisp neutrals,
  pill-shaped primary actions and sharp-edged panels. The screen is
  read-only apart from one "Start order" button; its job is to show whose
  turn it is, what was heard and said, and the live order.
provenance: |
  Palette, spacing and type scale were adapted from a public analysis of a
  quick-service restaurant website. Brand-specific assets (logo, proprietary
  typeface, food photography) are intentionally excluded.
colors:
  primary: "#FFFFFF"
  accent: "#FFBC0D"
  on-primary: "#292929"
  ink: "#000000"
  body: "#292929"
  hairline: "#7C7C7C"
  accent-1: "#C08B00"
  accent-strong: "#BA8700"
  surface: "#F7F7F7"
typography:
  fontFamily: "system-ui, -apple-system, 'Segoe UI', Roboto, Ubuntu, Cantarell, 'Helvetica Neue', Arial, sans-serif"
  display:
    fontSize: 54px
    fontWeight: 700
    lineHeight: 1.04
    letterSpacing: -0.15px
  heading-md:
    fontSize: 36px
    fontWeight: 700
    lineHeight: 1.11
    letterSpacing: -0.15px
  heading-sm:
    fontSize: 28px
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: -0.15px
  heading-xs:
    fontSize: 16px
    fontWeight: 700
    lineHeight: 1.25
    letterSpacing: 0px
  body-md:
    fontSize: 16px
    fontWeight: 400
    lineHeight: 1.5
    letterSpacing: -0.15px
  body-md-tight:
    fontSize: 16px
    fontWeight: 400
    lineHeight: 1.43
    letterSpacing: -0.15px
  body-md-strong:
    fontSize: 16px
    fontWeight: 700
    lineHeight: 1.5
    letterSpacing: -0.15px
  button-md:
    fontSize: 16px
    fontWeight: 400
    lineHeight: 1.5
    letterSpacing: 0px
  button-md-strong:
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
  focus: 2px
  ring: 4px
elevationStrategy: color-blocking
themes:
  default: light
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
  dark:   # derived; not used in v0.1.0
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
    typography: "{typography.button-md-strong}"
    textColor: "{colors.body}"
    border: "1px solid {colors.accent-1}"
    height: 48px
    padding: "12px 32px"
    rounded: "{rounded.full}"
    backgroundColor: "{colors.accent}"
  button-outline:   # kept for later versions; unused in v0.1.0
    typography: "{typography.button-md-strong}"
    textColor: "{colors.body}"
    border: "1px solid {colors.hairline}"
    height: 48px
    padding: "11px 16px"
    rounded: "{rounded.full}"
    backgroundColor: "{colors.primary}"
  state-indicator:
    size: 160px
    sizeNarrow: 120px
    ringWidth: "{borderWidths.ring}"
  state-label:
    typography: "{typography.heading-xs}"
    textColor: "{colors.ink}"
  caption-customer:
    typography: "{typography.body-md}"
    textColor: "{colors.body}"
  caption-agent:
    typography: "{typography.heading-sm}"
    textColor: "{colors.ink}"
  order-panel:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.none}"
    padding: "{spacing.xl}"
    width: 400px
  order-line:
    typography: "{typography.body-md}"
    nameTypography: "{typography.body-md-strong}"
    textColor: "{colors.body}"
    divider: "1px solid {colors.hairline}"
  order-total:
    typography: "{typography.heading-md}"
    textColor: "{colors.ink}"
states:
  button-hover:
    target: button
    state: hover
    backgroundColor: "#FFCC49"
  button-active:
    target: button
    state: active
    transform: "scale(0.96)"
  button-focus-visible:
    target: button
    state: focus-visible
    backgroundColor: "#FFCC49"
    outline: "2px solid {colors.ink}"
    outlineOffset: 2px
  button-disabled:
    target: button
    state: disabled
    opacity: 0.5
breakpoints:
  - name: narrow
    maxWidth: 1023
    layout: single-column
    indicatorSize: 120px
    agentCaptionPx: 22
  - name: wide
    minWidth: 1024
    layout: two-column
    containerWidth: 1194
    indicatorSize: 160px
    agentCaptionPx: 28
---

# Drive-Thru Assistant Design System

## 1. Visual Theme & Atmosphere

A bold, energetic, appetite-driven look built for speed and clarity. A warm golden accent (`{colors.accent}` — `#FFBC0D`) sits against crisp white and near-black neutrals. Depth comes from colour blocking, never shadows. Primary actions are pill-shaped; panels are sharp-edged.

The screen has one job: let a customer at a drive-thru see, at a glance, **whose turn it is**, **what was heard and said**, and **what is in the order**. Nothing on the screen is typed into; the only interactive element is the "Start order" button.

**Key characteristics:**
- Golden accent paired with black text and white surfaces
- Bold, oversized headings with tight letter-spacing
- Pill-shaped primary button; sharp-edged panels
- An always-visible agent-state indicator is the visual centrepiece
- High contrast throughout (WCAG AA for text, 3:1 for graphical objects)
- Flat: no shadows, no gradients

**Never in the UI:** any logo or brand mark, any restaurant or brand name, food photography, text inputs, chat boxes or typed fallbacks.

## 2. Color Palette & Roles

### Primary
- **Accent** (`{colors.accent}` — `#FFBC0D`): the Start order button fill, the Speaking indicator fill and decorative highlights. Fails contrast against white (1.69:1), so it never carries meaning on white by itself: use it as a fill behind ink, or on dark ink.
- **White** (`{colors.primary}` — `#FFFFFF`): page background.

### Accent variants
- **Accent strong** (`{colors.accent-strong}` — `#BA8700`): rings and arcs drawn directly on white (3.20:1). Use it wherever gold must be visible against white.
- **Bronze** (`{colors.accent-1}` — `#C08B00`): 1px border on accent-filled shapes so their edge reads against white (3.03:1).

### Neutrals
- **Ink** (`{colors.ink}` — `#000000`): headings, the agent caption, state labels, the order total.
- **Body** (`{colors.on-primary}` / `{colors.body}` — `#292929`): body text, the customer caption, order lines; also the Done indicator fill. 14.55:1 on white, 13.58:1 on the order panel surface.
- **Hairline** (`{colors.hairline}` — `#7C7C7C`): 1px dividers and the Thinking track. Not for text.
- **Surface** (`{colors.surface}` — `#F7F7F7`): the order panel background.

### Contrast reference

| Foreground | Background | Ratio | Use |
|---|---|---|---|
| `#292929` | `#FFFFFF` | 14.55 | body text |
| `#292929` | `#F7F7F7` | 13.58 | order panel text |
| `#292929` | `#FFBC0D` | 8.63 | button label, Speaking bars |
| `#FFFFFF` | `#292929` | 14.55 | Done check mark |
| `#BA8700` | `#FFFFFF` | 3.20 | Listening ring, Thinking arc |
| `#7C7C7C` | `#FFFFFF` | 4.17 | dividers, Thinking track |
| `#FFBC0D` | `#FFFFFF` | 1.69 | never as the only signal |

## 3. Typography Rules

### Font family
The system UI stack: `{typography.fontFamily}`. No web fonts and no font files to ship; on Ubuntu it resolves to the Ubuntu or Cantarell face. Use `font-variant-numeric: tabular-nums` for all prices and quantities so columns align.

### Hierarchy

| Role | Size | Weight | Line height | Letter spacing | Used for |
|---|---|---|---|---|---|
| Display | 54px | 700 | 1.04 | −0.15px | Idle screen heading (wide) |
| Heading Medium | 36px | 700 | 1.11 | −0.15px | Idle heading (narrow), order total |
| Heading Small | 28px | 700 | 1.15 | −0.15px | Agent caption, order panel title |
| Heading XSmall | 16px | 700 | 1.25 | 0px | State label, caption labels |
| Body | 16px | 400 | 1.5 | −0.15px | Customer caption, order line details |
| Body Tight | 16px | 400 | 1.43 | −0.15px | Modifier lists under a line item |
| Body Strong | 16px | 700 | 1.5 | −0.15px | Item names, line prices |
| Button Strong | 16px | 700 | 1.25 | −0.15px | Start order button |

### Principles
- **Two weights only**: 400 and 700.
- **Tight tracking**: −0.15px on most roles; 0px on Heading XSmall.
- **Compressed heading leading** (1.04–1.15) for punchy headings.

## 4. Screen & Components

### Screen states
The backend sends the agent state over the WebSocket; the frontend renders exactly that state and never infers one. Every state shows a visible text label next to the indicator, so colour and motion are never the only signal.

| State | Indicator | Label | Rest of screen |
|---|---|---|---|
| Idle | hidden | — | Heading "Ready to order?" and the Start order button, centred |
| Listening | white disc, 4px `#BA8700` ring; the disc scales with mic level | "Listening" | Captions and order panel visible |
| Thinking | 4px `#7C7C7C` track with a rotating `#BA8700` arc (quarter circle); mic closed | "Thinking" | Customer caption shows the transcript once available |
| Speaking | `#FFBC0D` disc with 1px `#C08B00` border; five `#292929` bars follow playback amplitude | "Speaking" | Agent caption shows the reply |
| Done | `#292929` disc with a white check mark | "Order complete" | Order panel shows the confirmed order |

### Start order button (button-filled)
- Background `{colors.accent}`, text `{colors.body}`, border 1px `{colors.accent-1}`, pill (`{rounded.full}`)
- Height 48px, padding 12px 32px, Button Strong type
- Hover: background `#FFCC49`. Active: `scale(0.96)`. Focus-visible: background `#FFCC49`, 2px solid `#000000` outline, 2px offset
- After it is clicked it is disabled while the browser asks for the mic, then disappears; the session is voice-only from then on. If something fails, the button comes back with a message (see Failure message)

### Failure message
- Shown on the Idle screen between the heading and the button, in Body, `{colors.body}`; no error colour or icon. It clears on the next click
- Microphone denied or lost: "Microphone access is needed to order."
- Connection lost: "Connection lost. Please start again."
- Backend failure: "Something went wrong. Please start again."
- The order in progress is dropped. When the connection or the mic is lost the frontend shows Idle by itself; this is the only time it does not wait for the backend. If the order was already confirmed, no message is shown

### Agent-state indicator
- 160px circle (120px on narrow screens), centred above the captions, with the state label 12px below
- **Listening level**: the frontend may read the mic level locally (Web Audio analyser) to drive the scale, smoothed over ~100ms, range `scale(1.00)`–`scale(1.15)`. This is a level, not a state; the state still comes from the backend
- **Speaking bars**: 5 bars, 8px wide, 4px gap, `{rounded.full}` caps, height 16–64px driven by playback amplitude
- **Thinking arc**: one rotation per second, linear, infinite
- State changes cross-fade over 200ms ease-out

### Captions
- Show only the latest turn: what the customer said, then what the agent replied
- **Customer caption**: label "You said" (Heading XSmall, `{colors.body}`), then the transcript in Body
- **Agent caption**: Heading Small (22px on narrow), `{colors.ink}`, max width 640px
- Both captions live in an `aria-live="polite"` region

### Order panel
- Background `{colors.surface}`, sharp corners, padding `{spacing.xl}` (24px); 400px wide on wide screens, full width on narrow
- Title "Your order" in Heading Small; empty state "Your order will appear here." in Body
- **Order line**: quantity and item name in Body Strong (`2 × Cheeseburger`), size and modifiers below in Body Tight, line price right-aligned in Body Strong with tabular numerals; 1px `{colors.hairline}` divider between lines, `{spacing.sm}` (12px) vertical padding
- **Total row**: label "Total" in Heading XSmall, amount in Heading Medium, right-aligned, separated by a 2px `{colors.body}` rule
- Only the order lines scroll; the title and total stay in view, and the line that changed is scrolled into view
- **After Done**: the confirmed order stays for 15 seconds, then the backend sends Idle and the Start order button returns
- **Done**: title changes to "Order confirmed" and a 4px `{colors.accent}` bar runs along the panel's top edge
- Every price and total shown is the value the backend sent. The frontend never adds, multiplies or rounds prices

## 5. Layout Principles

### Spacing system
Base unit `{spacing.xs}` (8px): 4, 8, 12, 16, 20, 24, 28, 32, 40, 48px.

### Grid
- **Wide (≥1024px)**: two columns inside a 1194px max container with 32px side padding. Left column: indicator and captions, vertically centred. Right column: the order panel, full viewport height
- **Narrow (<1024px)**: one column; indicator and captions first, order panel below. Minimum supported width 375px
- `{spacing.band}` (48px) between major regions

### Border radius
- `{rounded.full}`: the Start order button and the indicator circles only
- `{rounded.none}`: panels and everything else

### Border widths
- 1px: dividers and the accent-fill edge
- 2px: focus outlines, the total rule
- 4px: indicator rings and the Done bar

## 6. Depth & Elevation

Flat, colour-blocked design: no box-shadows, no gradients, no glassmorphism. Separation comes from the surface colour of the order panel against the white page.

Opacity: 1.0 by default; 0.5 for a disabled button.

## 7. Motion

Motion is functional: it shows that the system is listening, working or speaking. Nothing animates for decoration.

| Element | Motion | Duration |
|---|---|---|
| State change | cross-fade | 200ms ease-out |
| Listening disc | scale with mic level | ~100ms smoothing |
| Thinking arc | rotation | 1s linear, infinite |
| Speaking bars | height with amplitude | per animation frame |
| Button press | `scale(0.96)` | 100ms |

Under `prefers-reduced-motion: reduce`: no scaling, rotation or bar movement. Each state shows its static shape (full ring, a fixed quarter arc, bars at mid height, check mark), and the text label carries the state.

## 8. Do's and Don'ts

### Do
- Use `{colors.accent}` for the Start order button and as a fill behind ink
- Use `{colors.accent-strong}` when gold must be visible directly on white
- Always pair the indicator with its text label
- Keep text in `{colors.ink}` or `{colors.body}`
- Use tabular numerals for every price and quantity
- Keep the indicator visible in every state after Idle

### Don't
- Don't add a logo, brand mark, brand name or brand typeface anywhere in the UI
- Don't use food photography or illustration
- Don't add any text input, chat box, keyboard shortcut or typed fallback
- Don't rely on `#FFBC0D` against white as the only signal (1.69:1)
- Don't use `{colors.hairline}` for text
- Don't add shadows, gradients or decorative animation
- Don't compute or reformat amounts in the frontend beyond displaying the backend's values

## 9. Agent Prompt Guide

### Quick reference
- **Start order button**: `#FFBC0D` fill, `#292929` text, `#C08B00` 1px border, pill
- **Page**: `#FFFFFF`; **order panel**: `#F7F7F7`
- **Headings and agent caption**: `#000000`; **body and order lines**: `#292929`
- **Rings on white**: `#BA8700`; **track and dividers**: `#7C7C7C`
- **Font**: the system UI stack, weights 400 and 700 only

### Iteration guide
1. The backend owns the agent state; render it, never infer it.
2. Each state needs its shape, its colour and its text label.
3. Respect `prefers-reduced-motion`.
4. Gold on white needs `#BA8700`; `#FFBC0D` is for fills.
5. Prices come from the backend unchanged.
6. One button, no inputs, no brand assets.

## 10. Known Gaps

- **Semantic colours**: no error or success colours are defined; v0.1.0 does not need them.
- **Dark theme**: tokens are kept in the front matter but unused in v0.1.0.
- **Audio-reactive visuals in tests**: the Listening and Speaking motion is driven by live audio levels; tests should check the state and label, not the animation.
