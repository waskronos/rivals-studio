# Reusable costume effects workflow

This build uses the selected hero ID, default costume ID, target costume ID and optional parent costume ID. It does not distribute a prebuilt Mr. Malignance effects package or gate generation on his ID.

## SFX

1. Read the current default and target Wwise banks from installed archives, checking patches before the base bank. For a chroma, try its catalogue parent if it has no bank.
2. Ask the configured XzoundWave executable to name media in the extracted banks.
3. Match event suffixes. Keep default variation slots and assign source variants by sorted rank, as in the confirmed Malignance test. Report variation-count differences.
4. For renamed upgrade events, compare Play actions and their media. Ignore ResetPlaylist ancestry. A unique extra Play action with one embedded sound can be built with XzoundWave's addlayer command.
5. Merge added objects and append-only actor-mixer child lists. Reject conflicting IDs or unrelated graph edits. Replace mapped embedded media in the default bank, retaining every unrelated chunk and sound.
6. Package only the selected default bank into its own SFX PAK. Extract it again and compare the bank bytes.

Loose streamed media, ambiguous multi-sound added actions, unmatched event names and source-only triggers are reported rather than guessed. New music layers are not inferred solely from variation counts.

## VFX

1. Extract the selected hero's particle packages from the installed game.
2. Find selected costume and parent-costume systems with matching default paths. Exclude MVP, lobby, emote and explicit environment/wall effects.
   Also read the costume's upgrade-slot effects under `Characters/<hero>/<costume>/Slots/UpgradedSkinFX/<slot>/`. These are the effects an outfit attaches to its abilities, such as an ultimate. Each one is paired with the default costume's slot effect of the same relative path. Cue blueprints in these folders hold gameplay logic and are never copied. Only `NS_` and `P_` particle systems are.
3. Copy the native costume asset and companions to the default path. Rewrite only exact self-package FStrings, including UE numeric-instance name forms, with equal-length default identifiers. Keep imported costume mesh, texture and material references unchanged.
4. Build a separate VFX IoStore trio and extract it again using base-game context. Confirm each default override path and internal package identity.

This is an exact-counterpart importer. A costume effect with no default counterpart, or with several possible counterparts, is reported and skipped. Costumes that route effects through other tables still need further mapping. Offering VFX generation for every costume does not imply that every costume has a directly replaceable particle system.

## Integration

Appearance generation stays on the pinned upstream workflow. Optional SFX/VFX outputs are generated from the same selection and registered disabled as independent components. All outputs are validated before registration; component copies and registry entries commit together. Components of the same costume may coexist. Different costume packages for one hero conflict. Configure XzoundWave.exe in Setup for SFX.

## Verification performed on 2 December 2026

- Original research checkpoints were reread: Mr-Malignance-Confirmed-Logic.md and Coastal-Couple-SFX-Confirmed-Checkpoint.md.
- Generic Mr. Malignance VFX: three default-target particle overrides built and extracted successfully.
- Generic Mr. Malignance SFX: 74 distinct media replacements plus one extra Play-action layer, with bank readback. The earlier confirmed media-only test replaced 75; this build keeps one source cue as its own layer instead of selecting it as an alternative. This revised behavior is not yet confirmed in game.
- Generic Coastal Couple SFX: 228 distinct media replacements and both ultimate music layers (750322311 and 521226782), with bank readback. This broader build is not yet confirmed in game.
- White Fox Jade Majesty: the first build only scanned `VFX/Particles/Characters/<hero>/` and found no exact counterparts. That scan missed the upgrade-slot folder, which is now read too. Not yet re-tested in game.
- 72 Node tests and four focused Python tests passed. Production UI build passed. No desktop UI or in-game test was performed for this release.

Reports remain in each generation job under costume-sfx/report.json and costume-vfx/report.json. They contain matched events, layers, excluded/unresolved assets and readback results. Never treat a successful build as a successful in-game test.

## Update, 3 December 2026

Extracted assets for Cherry Delight (1031308) showed its in-match effects under `Characters/1031/1031308/Slots/UpgradedSkinFX/3910310002/103171/` as twelve `NS_103171_*` systems, with three `Cue_Ability_Loop_*_BP` blueprints beside them. The earlier scope read only the particle folder, so none of this was found. The scan now covers the slot folders of the costume, any parent costume and the default costume. The pairing logic is covered by tests in `tests/test_costume_effects.py`, using a fixture that mirrors that layout. The default costume's own slot layout has not been read from the game yet, so in-game results are unconfirmed.
