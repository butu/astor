# Name and logo

Notes from the naming discussion (2026-12-04). The **word mark** exists since 2026-12-05: `docs/logo.svg` (black) and
`docs/logo-white.svg` ("ASTOR" with "Astrophotography Organizer" below); the app header shows the "ASTOR" part. The
icon (app icon, favicon) is still open – the brief for it follows.

## Name

**Astor – Astrophotography Organizer.** "AST" from Astrophotography, "OR" from Organizer. Astor does more than
organize: it measures, rates and sorts out frames and stacks them – the subtitle stands for the whole job of keeping
astro captures in order.

- Before version 1.0 the program was called **b2stacker** (and, earlier, AstroStack). Internal names keep the old
  name (see ARCHITECTURE.md).
- PyPI package: `butu-astor` (`astor` is taken by an unrelated Python library). Import package: `astrostack`.
- Written "Astor" in text, `astor` for commands, MCP entries and identifiers.

## Typeface

A geometric sci-fi typeface that reads as "astro", in the spirit of the Astro B2 logo (whose A has no crossbar).
Candidates, all free on Google Fonts and therefore fine for an open source project:

- **Orbitron** – very geometric and futuristic (first choice)
- **Michroma** – wide, calm, a bit more elegant
- **Audiowide** – rounder, more playful

The A of the word mark has **no crossbar**, like the Astro B2 logo.

## Logo

Word mark "ASTOR" with a small **icon to the left**. The icon is also the app icon.

**Chosen idea – the card star:**

1. Start with a square and cut a quarter circle out of each corner. What is left is a four-pointed star with concave
   sides.
2. Split the star into pieces with narrow gaps. The pieces stand for single frames or cards that are sorted and add
   up to one star again – what Astor does with the captures.
3. Round the corners of the pieces so they look like cards or photos; round the star points only slightly so the star
   stays crisp.

Variant to try: instead of a straight cross, cut the star with **two slanted gaps that meet at the top**. The gaps
then draw the A without a crossbar in the negative space (three pieces instead of four) – the A is only noticed at
second glance.

**Alternative:** a 2 × 2 grid of rounded squares like a picture gallery, with the top right square replaced by a
four-pointed star (the best frame). Less clever, but understood immediately.

**Rejected:** a star inside the A, a slide projector or an open book (too detailed for an app icon), a mascot.

## Requirements

- Must work at 16 px (tray, browser tab) – few, simple shapes.
- Works in one colour; on dark and on light backgrounds.
- Deliverables: `packaging/astrostack.ico` (multi-size), SVG for README and the UI, favicon.
