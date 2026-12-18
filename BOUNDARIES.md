# Boundaries: Graphic Novel vs. Game

The graphic novel and the multiplayer game (Unacceptable Online) are two separate products that share one universe. This file defines where each one starts and stops.

## 1. One-way dependency

```
        Canon (this repo)
         /            \
   GraphicNovel     Unacceptable Online
```

- Canon feeds both products.
- The graphic novel never depends on game files, and the game never depends on book files.
- Neither product redefines canon locally. If a story or game need requires a canon change, change Canon first.

## 2. What belongs where

| Content | Canon | GraphicNovel | Unacceptable Online |
|---|---|---|---|
| Character identity, origin, motivation, relationships | Owns | Reads | Reads |
| Factions, world rules, timeline | Owns | Reads | Reads |
| Visual style guide (palette, silhouettes, tone) | Owns | Reads | Reads |
| Issue scripts, page layouts, panels, lettering | No | Owns | No |
| Story arcs, pacing, cliffhangers | No | Owns | No |
| Stats, cooldowns, damage, balance numbers | No | No | Owns |
| Level design, netcode, UI, matchmaking | No | No | Owns |
| Class ability names and fantasy (names only) | Owns | Reads | Reads |
| Ability mechanics (how they work in play) | No | No | Owns |
| Game-only side stories and mission text | Tagged only | No | Owns |
| Book-only scenes and dialogue | Tagged only | Owns | No |

## 3. Scope tags

Every canon entry (character, faction, event, location, item) carries one tag in its header:

- `[shared]` usable in both products
- `[book-only]` appears only in the graphic novel
- `[game-only]` appears only in the game

Untagged entries are treated as `[shared]` only after the owner approves them. A product may not use an entry tagged for the other product.

## 4. Spoilers and release gating

- Each canon entry may carry `Reveal:` with the issue number or game release that first shows it publicly.
- The game must not reveal a `[shared]` plot fact before the book reveals it, and the book must not reveal a game-only secret early, unless the owner marks a deliberate crossover.
- Release dates for both products are tracked in the planning board. A canon change that moves a reveal is logged in CANON-CHANGELOG.md.

## 5. Where the two may differ

- Gameplay may simplify or stylize. A character can be weaker, stronger or differently equipped in the game than in the book without breaking canon, as long as identity, motivation and relationships stay the same.
- Mechanics never override story. If a game mechanic contradicts a story fact, the story fact wins and the mechanic is reframed.
- Anything that truly diverges is marked `Alt-continuity:` on the entry so neither team treats it as a mistake.

## 6. Precedence when sources conflict

1. LOCKED facts in `canon/BRAIN.md` in `KingVacua/VacuaInterval`
2. Approved entries in this repo
3. Published graphic novel pages
4. Shipped game content
5. Drafts in any repo

The owner (Vacua) resolves disputes and records the outcome in CANON-CHANGELOG.md.

## 7. Access separation

- Book contributors (writer, penciller, inker, colorist, letterer) have write access to GraphicNovel only, and read access to Canon.
- Game contributors (developer, designer, QA) have write access to Unacceptable Online only, and read access to Canon.
- Only the owner approves changes to Canon, `roles.json` and the workflows.
- Unreleased material in one product is not shared with the other team beyond what its Canon entry needs.

## 8. Assets and licensing

- Each asset records who made it and under what agreement. The book's final artwork is not reused in the game, and game assets are not reused in the book, unless the creator's agreement explicitly allows it.
- Reference art lives in Canon only if it is approved for both products.

## 9. Change process

1. Open a pull request in Canon with the change and a CANON-CHANGELOG.md entry.
2. The entry lists affected book issues and affected game content.
3. The owner approves.
4. Each product repo updates its own work in a separate pull request.
