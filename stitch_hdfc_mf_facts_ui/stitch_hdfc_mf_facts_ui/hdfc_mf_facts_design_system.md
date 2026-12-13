---
name: "HDFC MF Facts — Institutional FAQ Design System"
description: "A calm, documentary light-mode design system for the HDFC Mutual Fund FAQ Assistant, built around high legibility, strict compliance boundaries, and source-verified clarity."
---

## Overview

**HDFC MF Facts** (HDFC Mutual Fund FAQ Assistant) is a public-education, facts-only Mutual Fund FAQ tool for selected HDFC Mutual Fund Direct Growth schemes. The interface embodies institutional trust, SEBI/AMFI-adjacent restraint, and documentary clarity—never hype fintech, trading dashboards, or gamified AI chat.

The aesthetic pairs generous off-white breathing room with crisp documentary surfaces, deep charcoal-navy typography, and a single restrained teal-navy accent. Factual answers are presented as calm, verified reference cards with a single source link and source-update date, while compliance refusals use a distinct warm stone-amber surface treatment so users immediately recognize policy boundaries without feeling scolded.

## Colors

The palette pairs a welcoming, trustworthy **ocean teal (`#00546B` / `#0D6E8A`)** primary accent with an **airy sky-tinted off-white canvas (`#F7F9FF`)**, soft ice-blue rails (`#ECF4FF`), and pure white (`#FFFFFF`) documentary answer cards. Semantic roles clearly separate verified facts from compliance refusals and system errors:

- **Primary (`#00546B`) & Primary Container (`#0D6E8A`)**: Friendly, institutional ocean teal used for the brand wordmark, primary send action, user bubbles, and verified source links.
- **Secondary (`#006686`) & Secondary Container (`#C0E8FF`)**: Crisp sky-teal tints for verified-fact badges, icon containers, and hover states on example questions.
- **Refusal / Compliance (`#FFEDE5` / `#532200`)**: Warm, approachable amber-sand surface with deep umber text used exclusively for compliance refusals, privacy/PII blocks, and performance redirects.
- **Error (`#FFDAD6` / `#93000A`)**: Reserved strictly for API or network connection failures.

```yaml
colors:
  light:
    primary: "#00546B"
    on-primary: "#FFFFFF"
    primary-container: "#0D6E8A"
    on-primary-container: "#FFFFFF"
    secondary: "#006686"
    on-secondary: "#FFFFFF"
    secondary-container: "#C0E8FF"
    on-secondary-container: "#003547"
    tertiary: "#813800"
    on-tertiary: "#FFFFFF"
    tertiary-container: "#FFEDE5"
    on-tertiary-container: "#532200"
    error: "#BA1A1A"
    on-error: "#FFFFFF"
    error-container: "#FFDAD6"
    on-error-container: "#93000A"
    background: "#F7F9FF"
    on-background: "#0E1D29"
    surface: "#F7F9FF"
    surface-dim: "#CCDCED"
    surface-bright: "#FFFFFF"
    surface-container-lowest: "#FFFFFF"
    surface-container-low: "#ECF4FF"
    surface-container: "#E2EFFF"
    surface-container-high: "#DAEAFC"
    surface-container-highest: "#D5E4F6"
    on-surface: "#0E1D29"
    surface-variant: "#DBE4E9"
    on-surface-variant: "#3F484D"
    outline: "#6F787D"
    outline-variant: "#BFC8CD"
    inverse-surface: "#23323F"
    inverse-on-surface: "#E7F2FF"
```

## Typography

The type system pairs **PT Serif** exclusively for the hero-level brand wordmark with **PT Sans** for all UI headings, chat messages, and controls, and **Spline Sans Mono** for source dates (`YYYY-MM-DD`) and source URLs.

- **Brand Wordmark (`display-lg` / `display-lg-mobile`)**: `PT Serif` establishes institutional authority at the top of the welcome state without intruding on functional UI copy.
- **UI & Content (`PT Sans`)**: Open counters and strong x-height keep 1–3 sentence factual answers, example question chips, and sticky disclaimers effortlessly scannable on both desktop and mobile.
- **Metadata (`Spline Sans Mono`)**: Used with `tabular-nums` for `last_updated_from_sources` dates and source citation domains.

```yaml
typography:
  display-lg:
    fontFamily: "PT Serif"
    fontSize: 36px
    fontWeight: 700
    lineHeight: 44px
    letterSpacing: -0.4px
  display-lg-mobile:
    fontFamily: "PT Serif"
    fontSize: 28px
    fontWeight: 700
    lineHeight: 34px
    letterSpacing: -0.25px
  headline-lg:
    fontFamily: "PT Sans"
    fontSize: 24px
    fontWeight: 700
    lineHeight: 32px
    letterSpacing: -0.2px
  headline-md:
    fontFamily: "PT Sans"
    fontSize: 20px
    fontWeight: 700
    lineHeight: 28px
    letterSpacing: 0px
  title-lg:
    fontFamily: "PT Sans"
    fontSize: 18px
    fontWeight: 700
    lineHeight: 26px
    letterSpacing: 0px
  title-md:
    fontFamily: "PT Sans"
    fontSize: 16px
    fontWeight: 700
    lineHeight: 24px
    letterSpacing: 0px
  body-lg:
    fontFamily: "PT Sans"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 26px
    letterSpacing: 0px
  body-md:
    fontFamily: "PT Sans"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 22px
    letterSpacing: 0px
  label-lg:
    fontFamily: "PT Sans"
    fontSize: 14px
    fontWeight: 700
    lineHeight: 20px
    letterSpacing: 0.1px
  label-sm:
    fontFamily: "PT Sans"
    fontSize: 12px
    fontWeight: 700
    lineHeight: 16px
    letterSpacing: 0.2px
  mono-sm:
    fontFamily: "Spline Sans Mono"
    fontSize: 12px
    fontWeight: 400
    lineHeight: 18px
    letterSpacing: 0px
```

## Layout & Spacing

The layout uses a **centered single-column reading measure** (`max-w-3xl`) for the core FAQ conversation, optionally paired on desktop (`1280px`) with a quiet, slim side rail (`280px`) listing the five covered HDFC Direct Growth schemes (names only, no metrics). Mobile (`390px`) stacks the composition into a single fluid column with a persistent sticky disclaimer bar that never scrolls out of view.

A strict `4px` / `8px` spacing scale governs all padding and gaps:

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 48px
  page-margin: 24px
```

## Elevation & Depth

Hierarchy relies on **tonal surface contrast and crisp 1px hairline borders** (`outline-variant` `#C0C8CC`) rather than heavy drop shadows or frosted glass.

- **Canvas (`surface` `#F8F9FB`)**: Calm, neutral reading ground.
- **Documentary Answer Card (`surface-container-lowest` `#FFFFFF`)**: Crisp white card with a subtle `1px` `outline-variant` border and minimal ambient shadow, elevating verified answers cleanly from the canvas.
- **Compliance Refusal Card (`tertiary-container` `#FFEEE1`)**: Flat, unshadowed warm stone-amber surface with a subtle border to visually separate policy boundaries from factual answers.
- **No glassmorphism, no backdrop-blur, no neon glows, no heavy shadows.**

## Shapes

Corners are crisp and understated—structured enough for an institutional financial reference tool, soft enough to feel approachable.

```yaml
rounded:
  sm: 4px
  DEFAULT: 8px
  md: 12px
  lg: 16px
  full: 9999px
```

## Motion & Micro-interaction

Motion is minimal and purposeful: at most two subtle transitions—a gentle vertical entrance for new answer/refusal cards and a calm opacity pulse on the `"Looking up sources…"` indicator. Nothing loops decoratively, and no flashy AI orbs or shimmer gradients are used.

```yaml
motion:
  state-change:
    duration: 120ms
    delay: 0ms
    timingFunction: ease-out
  message-enter:
    duration: 220ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  source-pulse:
    duration: 1400ms
    delay: 0ms
    timingFunction: ease-in-out
```

## Voice & Content Strategy

- **Tone**: Calm, objective, institutional, and plain-spoken. Answers are strictly 1–3 short sentences stating verified scheme facts without adjectives, enthusiasm, or advice.
- **Capitalisation**: Sentence case for all UI labels, example questions, and disclaimers. Title case only for official HDFC Mutual Fund scheme names.
- **Compliance & Citations**: Every factual answer displays **exactly one** clickable source URL and a `Last updated from sources: YYYY-MM-DD` line, followed by the repeated disclaimer `Facts-only. No investment advice.`
- **Refusals**: Polite, neutral, and non-judgmental. Never lecture; state what the assistant can and cannot do and provide one official educational or factsheet link.
- **Dates & Numbers**: All dates use ISO `YYYY-MM-DD` in `tabular-nums` monospace. Percentages and currency values use exact source figures without rounding or decorative badges.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Banner** → `@components/banner.html` — `banner-info`, `banner-with-action`, `banner-dismissible`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Input Field** → `@components/input-field.html` — `input-field-text`, `input-field-icon`
- **Typography** → `@components/typography.html` — `typography-display`, `typography-body`, `typography-label`
