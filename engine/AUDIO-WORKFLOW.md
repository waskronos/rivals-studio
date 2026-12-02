# Wwise audio build path

`xzound_bridge.py` uses the installed XzoundWave CLI to inspect the current
game's Wwise events and build bank PAKs. The manifest supplies explicit event
and media pairings. XzoundWave is MIT licensed; its binary is configured by
the user and is not bundled here.

Run with `py -3 engine/xzound_bridge.py manifest.json` from the project root.
For a first pass over any costume, use a manifest with `mode: "map"`,
`xzoundwave`, `defaultSkins` (include special forms), `sourceId`, and `output`.
The output lists every ability event, exact suffix matches, unmatched default
events, and source-only events. Every match remains a candidate until media
and in-game playback are checked. For C&D default, use only `1025001`:
`1025303` is the separate Ice Pas de Deux costume, not Cloak's default form.
The corrected C&D map has 59 default ability events and three source-only
Coastal events.

For ordinary ability sounds, specify `cues` with `defaultEvent`, `sourceEvent`,
and `mediaPairs` (each pair has `default`, `source`, and either `sourceWem` or
`sourceBank`). A missing `mediaPairs` matches by index only when both events
contain the same number of media IDs. Inspect and listen before accepting that
mapping. `allowedBanks` prevents a shared media ID from silently rebuilding
other skins' banks. The output includes `sound-map.json` and a PAK.

For a costume-exclusive sound such as Coastal Couple's Q music, specify a
single `layer` with `defaultBank`, `defaultBankSkin`, `defaultEvent`,
`sourceBankSkin`, `sourceBank`, `sourceEvent`, and `sourceMedia`. The bridge
extracts the embedded WEM from the source bank and invokes XzoundWave
`--addlayer`. The original default event media remains present. This route
supports one layer per manifest; additional layers in the same bank need a
single project build or a verified merge to avoid overwriting one another.

For automatic source extraction, provide `paksDir`, `uassettool`, and the
session's `aesKey` at build time, plus `sourceBankName` in the layer. The
bridge searches the newest patch archive before the base Wwise archive and
extracts the requested media into the job folder. No game audio or AES keys
are bundled. A built PAK
is marked `built_readback_pending_game`: opening a bank proves its bytes,
but only an in-game check confirms the trigger and audible result.

## Costume voice lines (verified Doctor Strange path)

Voice lines are Wwise VO banks (`bnk_vo_<costumeId>.bnk`), separate from the
SFX banks. XzoundWave reads a staged `<defaultMediaId>-<note>.wem` and replaces
that media in the default bank. It can also author *new* voice-set entries for
triggers absent from the default set; that is a distinct operation that adds
subtitle and audience metadata and may require a `.utoc/.ucas/.pak` bundle.

Confirmed reference build: Doctor Strange default `1018001` and zombie
costume `1018800` (catalogue ID `1018800`, Doctor Strange in the Multiverse of
Madness). In the installed English(US) banks, both have 461 named events.
Normalizing the zombie event suffix `_play_800` to `_play` gave 461/461 exact
event matches and one-to-one named media matches. The 12 unnamed default
entries have identical embedded bytes in both banks. The mapping therefore
supports all 473 default entries: 461 swapped named clips, 12 byte-identical
unchanged clips. The full source WEMs were extracted from the installed game;
XzoundWave built the bank and read it back with 461 modded and 12 unchanged.
The delivery test PAK contains only the default English bank. This is an
offline-confirmed method, not yet verified in-game. Reproducible build script,
voice map, readback output, and test package are in the task workspace under
`audio-research/strange-vo/` and `Doctor-Strange-Zombie-Voice-Default-Test.zip`.

### Automatic availability assessment

Do not infer custom voice support just from a skin name, rarity, audio-bank
presence, or a larger bank: banks can be identical, share event structure,
contain unnamed media, or have changed subtitles/processing without new audio.
Inspect every selectable source costume against its actual default hero bank
and record evidence at event and media level.

For each candidate costume:

1. Resolve the costume ID and default hero ID from the current catalogue.
2. Locate the source and default VO banks per installed language, searching
   patch archives before the base Wwise archive. Mark missing banks separately.
3. Read XzoundWave's bank/event listing, preserving event paths, media IDs,
   variants, subtitles, and language. Normalize only known costume suffixes;
   never collapse ambiguous or duplicate event names.
4. Compare event topology and normalized names. Classify each event as exact
   counterpart, source-only, default-only, ambiguous, or absent.
5. For matched events, compare resolved media IDs and WEM content hashes/bytes.
   Same media bytes mean no audio difference for that entry; different bytes
   mean a candidate costume clip. Changed IDs alone are not proof of changed
   audio. Retain named and unnamed samples and embedded/loose media distinctions.
6. Compare trigger actions, variants/random containers, subtitles, speaker or
   audience routing, and bank processing where exposed. A changed clip does
   not establish that the costume adds a trigger or that the player hears it
   under the same conditions.
7. Build a manifest with per-event evidence and one global result:
   `custom_voice_confirmed`, `no_custom_voice_found`, `partial_or_ambiguous`,
   `bank_missing`, or `needs_live_playback`. `no_custom_voice_found` must say
   which languages and banks were scanned; it cannot mean no VO exists in
   languages or files not available locally.
8. For replacement candidates, build into the default bank only and verify
   the exact changed-media set against the manifest. For source-only lines,
   require an explicit trigger, subtitle, and audience selection before using
   XzoundWave's voice-set authoring route. Keep other languages untouched.
9. In-game verification remains a separate state: test the actual trigger,
   listener (self/ally/enemy), language, and variants. Never label an offline
   scan or PAK readback as gameplay-confirmed.

This covers positive, negative, incomplete, ambiguous, localized, duplicate,
unnamed, embedded, and new-trigger cases without silently guessing. It can
automatically answer whether the currently scanned game files contain custom
VO candidates; only a live test can confirm how they play in a match.

Known Coastal Q: the source `sfx_1025305_trans1_q_lvup_start_play`
plays media `521226782`, and the true default bank is `bnk_sfx_1025001.bnk`.
The source-only `lvup_start` event has no exact name counterpart in the
default bank. Do not route it through `1025303`, because that is another skin.
For the full-kit diagnostic build, the three existing random media in
`sfx_1025001_trans1_q_start_play` were replaced with the song in the default
bank. This tests the original media replacement path without relying on a
new Wwise action. In-game trigger confirmation is still required.
