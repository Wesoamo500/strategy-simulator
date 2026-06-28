---
name: Tactical Intelligence System
colors:
  surface: '#041710'
  surface-dim: '#041710'
  surface-bright: '#293d35'
  surface-container-lowest: '#01110b'
  surface-container-low: '#0b1f18'
  surface-container: '#10231c'
  surface-container-high: '#1a2e26'
  surface-container-highest: '#253931'
  on-surface: '#d1e8dc'
  on-surface-variant: '#c1c8c2'
  inverse-surface: '#d1e8dc'
  inverse-on-surface: '#21342c'
  outline: '#8b938d'
  outline-variant: '#414844'
  surface-tint: '#a5d0b9'
  primary: '#a5d0b9'
  on-primary: '#0e3727'
  primary-container: '#1b4332'
  on-primary-container: '#86af99'
  inverse-primary: '#3f6653'
  secondary: '#95d4b3'
  on-secondary: '#003824'
  secondary-container: '#12533a'
  on-secondary-container: '#87c6a5'
  tertiary: '#e9c400'
  on-tertiary: '#3b2f00'
  tertiary-container: '#c9a800'
  on-tertiary-container: '#4c3e00'
  error: '#ffb4ab'
  on-error: '#690005'
  error-container: '#93000a'
  on-error-container: '#ffdad6'
  primary-fixed: '#c1ecd4'
  primary-fixed-dim: '#a5d0b9'
  on-primary-fixed: '#002114'
  on-primary-fixed-variant: '#274e3d'
  secondary-fixed: '#b1f0ce'
  secondary-fixed-dim: '#95d4b3'
  on-secondary-fixed: '#002114'
  on-secondary-fixed-variant: '#0e5138'
  tertiary-fixed: '#ffe171'
  tertiary-fixed-dim: '#e9c400'
  on-tertiary-fixed: '#221b00'
  on-tertiary-fixed-variant: '#554600'
  background: '#041710'
  on-background: '#d1e8dc'
  surface-variant: '#253931'
  field-white: '#F8F9FA'
  replay-red: '#D90429'
  success-glow: '#40916C'
  border-muted: '#2D6A4F33'
  surface-elevated: '#122B22'
typography:
  display-lg:
    fontFamily: Oswald
    fontSize: 48px
    fontWeight: '700'
    lineHeight: '1.1'
    letterSpacing: -0.02em
  headline-lg:
    fontFamily: Oswald
    fontSize: 32px
    fontWeight: '600'
    lineHeight: '1.2'
    letterSpacing: 0.01em
  headline-md:
    fontFamily: Oswald
    fontSize: 24px
    fontWeight: '600'
    lineHeight: '1.2'
  headline-sm:
    fontFamily: Oswald
    fontSize: 20px
    fontWeight: '500'
    lineHeight: '1.2'
  body-lg:
    fontFamily: Inter
    fontSize: 18px
    fontWeight: '400'
    lineHeight: '1.6'
  body-md:
    fontFamily: Inter
    fontSize: 16px
    fontWeight: '400'
    lineHeight: '1.5'
  data-mono:
    fontFamily: JetBrains Mono
    fontSize: 14px
    fontWeight: '500'
    lineHeight: '1.4'
  label-caps:
    fontFamily: JetBrains Mono
    fontSize: 12px
    fontWeight: '700'
    lineHeight: '1.0'
    letterSpacing: 0.1em
  headline-lg-mobile:
    fontFamily: Oswald
    fontSize: 28px
    fontWeight: '600'
    lineHeight: '1.2'
rounded:
  sm: 0.125rem
  DEFAULT: 0.25rem
  md: 0.375rem
  lg: 0.5rem
  xl: 0.75rem
  full: 9999px
spacing:
  unit: 4px
  gutter: 24px
  margin-page: 48px
  card-padding: 20px
  container-max-width: 1440px
---

## Brand & Style

The design system is engineered for the high-stakes environment of professional sports strategy. It adopts a **Modern Corporate** style with a heavy emphasis on **Observability-First** data visualization. The personality is expert, analytical, and authoritative, designed to evoke the "War Room" intensity found in elite coaching booths and simulation labs.

The aesthetic utilizes high-contrast elements and technical precision to communicate real-time processing and strategic confidence. Every UI element is treated as a piece of telemetry, ensuring that users feel they are commanding a sophisticated engine rather than just viewing a report. 

Key visual principles include:
- **Functional Transparency:** Highlighting the "logic trail" of the AI agents.
- **Urgency through Contrast:** Using dark backgrounds to make action colors and status indicators pop with immediate clarity.
- **Structural Integrity:** Using borders and grids to anchor dense data sets, preventing cognitive overload during fast-paced simulations.

## Colors

This design system utilizes a **Dark Mode** foundation to reduce eye strain during prolonged sessions and to create a focused, immersive environment. 

### Palette Logic
- **Primary & Secondary:** Derived from "Stadium Grass" greens, these colors form the structural layers of the UI. The primary green is used for the deepest backgrounds, while the secondary green defines container surfaces.
- **Tertiary (Action):** The "Referee Yellow" is reserved for primary actions, critical alerts, and highlighting the "Current State" of a simulation.
- **Named Colors:**
    - `replay-red`: Used exclusively for "Failed" states, high-risk warnings, or stopping a simulation.
    - `field-white`: The primary text color, ensuring maximum legibility against dark backgrounds.
    - `success-glow`: A more vibrant green for "Succeeded" or "Converged" states.

### Status Indicators
Status colors must always be accompanied by the "Glowing" visual treatment described in the Elevation section to ensure they are the most prominent elements on the screen.

## Typography

The typography strategy splits roles between **Impact**, **Narrative**, and **Precision**.

- **Display & Headlines (Oswald):** Used for titles, section headers, and "Scoreboard" style statistics. The condensed nature of Oswald allows for large, impactful text that doesn't consume excessive horizontal space.
- **Body Text (Inter):** Used for agent reasoning, critic feedback, and long-form descriptions. Inter provides a clean, neutral balance to the aggressive headlines.
- **Data & Metadata (JetBrains Mono):** All simulation results, confidence scores, play types, and technical logs must use the monospaced font. This emphasizes the technical accuracy of the platform and ensures that numerical data aligns perfectly in tables and lists.

## Layout & Spacing

The design system employs a **Fixed Grid** model for desktop to maintain the integrity of complex data visualizations, transitioning to a fluid stack for mobile.

### Grid Model
- **Desktop:** 12-column grid with a 1440px max-width.
- **The Three-Up Pattern:** Within iteration cycles, content is divided into three equal columns (Coach, Simulator, Critic).
- **The Timeline Axis:** A vertical center-line or left-aligned track connects sequential iterations, using the `secondary_color_hex` for the path.

### Vertical Rhythm
A 4px baseline grid ensures consistent alignment of technical data. Component spacing should always be a multiple of this 4px unit (e.g., 8px, 16px, 24px). Large sections are separated by 48px or 64px to provide visual "breathing room" between complex simulation rounds.

## Elevation & Depth

Hierarchy is established through **Tonal Layering** and **Low-Contrast Outlines** rather than traditional drop shadows, maintaining a "digital-first" HUD (Heads-Up Display) aesthetic.

- **Base Layer:** The deepest green (`#081C15`), used for the main canvas.
- **Container Layer:** The primary green (`#1B4332`), used for cards and main content areas.
- **Interactive Layer:** Surfaces that can be clicked or expanded use the `surface-elevated` tint with a 1px solid border of `border-muted`.
- **Status Glows:** Critical statuses (Running, Success, Failed) use an outer "bloom" effect—a subtle, semi-transparent drop shadow using the status color itself (e.g., a red glow for errors) to simulate a lighted indicator on a physical console.
- **Subtle Grids:** Backgrounds may feature a 24px faint dot-grid pattern in `border-muted` to reinforce the "Simulator" environment.

## Shapes

The shape language is **Soft (0.25rem)**, leaning toward a precise, industrial feel. 

- **Containers:** Cards and input fields use the base 4px (0.25rem) radius.
- **Data Nodes:** Small data chips and status badges use the same 4px radius to maintain a consistent "blocked" look.
- **Functional Sharpness:** While corners are slightly softened to avoid a "Brutalist" harshness, they remain sharp enough to feel professional and technical.
- **Exceptions:** No pill-shaped elements are used in this system; even buttons follow the 4px soft-rectangle rule to maximize the usable area for text and icons.

## Components

### Buttons
- **Primary:** Background `tertiary_color` (Yellow), text black, 4px radius. High-visibility for "Start Simulation."
- **Secondary:** Transparent background, 1px border of `field-white`, text `field-white`.
- **Ghost:** No background or border, text `secondary_color`. Used for utility actions like "Copy Logs."

### Status Indicators (The "Light" System)
- **Running:** A pulsating yellow dot next to `data-mono` text.
- **Success:** A solid green dot with a 4px `success-glow` outer shadow.
- **Failed:** A solid red dot with a 4px `replay-red` outer shadow.

### Iteration Cards
- Use `surface-elevated` background.
- Header features a `label-caps` tag (e.g., "ITERATION 01").
- Content is split into three vertical panes with subtle 1px dividers.

### Input Fields
- Dark backgrounds (`#081C15`) with a 1px `secondary_color` border.
- Text enters in `data-mono` for precision.
- Focus state: Border changes to `tertiary_color` with a subtle inner glow.

### Data Visualization
- **Win Probability Bars:** Simple horizontal bars. Background is `border-muted`, fill is `success-glow`.
- **Connecting Arrows:** 2px thick lines with chevron heads, colored in `secondary_color` to show the flow between agents.