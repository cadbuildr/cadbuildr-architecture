# Changelog

All notable changes to `cadbuildr-architecture` are listed here. The format
follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions
follow [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-11-28

### Added

- Grids, levels and `GridDatum` (a `GridNode` interface on every intersection).
- Layered walls (`Wall`, `WALL_TYPES`, `WallLayer`): openings cut through every
  layer, hosted doors and windows, L-corner and T-junction joins.
- IRC R602 stud framing (`StudFrame`): stud layout at 16" / 24" or 400 / 600 mm,
  plates, king / jack studs, R602.7 headers, sills, cripples, and the
  R602.3(5) spacing check.
- Doors (US pre-hung and DIN 18101) and windows (US and metric sizes; fixed,
  casement, awning, hopper, single-hung, sliding) with an R310 egress check.
- Stairs (straight / L / U) sized by 2R + G, with checks per IRC R311.7,
  DIN 18065 or UK ADK.
- Slabs and footings (IRC R506 / R403.1), columns and beams (AISC, EN 10365
  sections), and a post-and-beam bay on a grid.
- Floor decks, gable / hip / shed roofs (R802 / R905 checks), guards (IRC R312
  / UK ADK), rooms and floor plans (R304 / R305 / R310), and a demo house.
