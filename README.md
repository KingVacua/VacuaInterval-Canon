# VacuaInterval Canon

Single source of truth for the VacuaInterval universe. Both the graphic novel and the multiplayer game (Rift Wardens) draw from this repo.

## Structure
- `characters/` one file per character, based on `_TEMPLATE.md`
- `factions/` groups, powers, conflicts
- `timeline/` ordered events across the universe
- `style-guide/` tone, naming rules, visual direction
- `CANON-CHANGELOG.md` every canon change, plus which comic issues and game content it affects
- `roles.json` who may change what

## Rules
1. Canon changes go through pull requests approved by the owner.
2. Every change gets a changelog entry listing affected comic issues and game content.
3. Downstream repos (GraphicNovel, RiftWardens) read from here and never redefine canon locally.
