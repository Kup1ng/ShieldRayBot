<!-- The sections AGENTS.md §12 asks every pull request to cover. Delete a section only when it truly does not apply. -->

## Problem

## How it works
<!-- Data model, flows, concurrency and failure handling. -->

## Migrations, permissions and settings
<!-- New migrations (revision id), permission keys added to FEATURE_PERMS, new settings. "None" if none. -->

## Tests
<!-- Focused tests, the security manifest and the full suite, with counts. Name any failure that also fails on a clean dev. -->

## User interface
<!-- Only for changes to the web panel or the Mini App (`frontend/`). Checklist from the end of DESIGN.md. -->
- [ ] Built from HeroUI, HeroUI Pro and the panel kit in `frontend/src/panel/ui`; colours, radii and type only from tokens.
- [ ] A new pattern is written into DESIGN.md in this pull request.
- [ ] At most one primary action, row actions in a «⋯» menu, icons from `Icon`.
- [ ] Empty, loading and error states.
- [ ] Seen on a phone (390 px) and on desktop, in the light and dark themes; screenshots attached.
- [ ] Motion follows DESIGN.md and stops under reduced motion.
- [ ] `npx tsc --noEmit -p .`, `npx vitest run` and `npx eslint src --quiet` pass in `frontend/`; `scripts/lint_changed.sh` passes.

## Out of scope and known limitations
