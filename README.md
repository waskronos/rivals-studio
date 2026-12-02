# Rivals Studio

A Windows app for swapping Marvel Rivals outfits, along with the sounds and effects that come with them.

It reads your own game files, builds small mod packages, and keeps them switched off until you turn one on. It never rewrites the game's original archives. Changing a skin should not need a weekend of hex editing, so this does the boring part.

Rivals Studio is an unofficial fan tool. It is not made by or connected to NetEase or Marvel. It does change what the game shows on your PC, so read the disclaimer at the bottom before you use it.

![All characters](docs/screenshots/characters.png)

## Why this exists

I wanted to see if one outfit's assets could stand in for another's. They can, within limits. Meshes, bones and joints have to line up, so you can't put Luna Snow's outfit on White Fox. I went down a rabbit hole of packages, chunk IDs, soundbanks and particle systems along the way.

This runs only on your own PC, with your own game files. Nothing is shared or distributed. It does change how the game looks and sounds, and modding can break the terms of service, so use it at your own risk.

## What it does

- Browse every hero and outfit in the catalogue. Outfit art and rarity (Rare, Epic, Legendary) are fetched for you. Chromas take the rarity of the outfit they belong to.
- Pick a hero and an outfit, then generate an appearance package.
- Tick SFX to carry the outfit's sounds over. Tick VFX to carry its particle effects over, including the effects that come from an outfit's upgrade slots.
- Packages are registered switched off. You enable one per hero in My Mods.
- Diagnostics can compare the sounds of two outfits and list what an effect file depends on.
- Setup downloads Retoc, UAssetTool, XzoundWave and the newest usmap from their own GitHub pages. It checks each file against the SHA-256 that GitHub publishes, then fills in the path for you. Nothing it downloads is run.

![Outfits for one hero](docs/screenshots/outfits.png)

![Dashboard](docs/screenshots/dashboard.png)

## What you need

- Windows 10 or 11.
- Marvel Rivals installed through Steam.
- Python 3.10 or newer with the `py` launcher. The processing engine runs on it.
- The .NET 10 Runtime, for XzoundWave. Windows offers it the first time XzoundWave starts.
- The game's archive key. The app does not ship one. You paste it in Setup, and it is only saved on your PC if you tick the box.
- Internet access for the tool downloads and artwork.

## First run

1. Download the zip from Releases and extract the whole folder. Open `RivalsStudio.exe`.
2. Open Setup. Press Auto-detect Steam, or browse to your Paks folder.
3. Under Get the tools, press Download and select for Retoc, UAssetTool, XzoundWave and the usmap. After every game update, download the usmap again.
4. Paste your archive key, then press Install or verify processing engine.
5. Open Characters and press Fetch all artwork. It takes a few minutes. You can stop it and carry on later.
6. Open Dashboard. Pick a hero and an outfit, tick SFX and VFX if you want them, and generate.
7. Open My Mods and enable the package. Start the game.

![Setup](docs/screenshots/setup.png)

## Limits

Please read this part. It saves you time.

- Packages are checked by reading them back out of the archive. That proves the files are well formed. It does not prove the game loads them the way you expect. Test in game, and keep the job log if something is off.
- VFX works by finding the outfit's effect and putting it where the default outfit's matching effect lives. If the default has no matching effect, nothing is built and the report says so. It does not guess. Read Effect coverage after each build.
- Cue Blueprints, which hold gameplay logic, are never copied. Only particle systems are.
- Streamed audio and music layers that cannot be matched safely are listed in the report, not guessed.
- A game update changes the mapping. Download the newest usmap before you generate anything.
- Effect swaps change how an ability looks, not how it works. A telegraph or warning could look different, so use your own judgement in ranked.

## Artwork

Outfit art comes from rivals.gs, with rivalskins.com as a fallback. The app asks for pages one at a time with a one second pause between requests, only when you press the button. It identifies itself and stops at the first refusal. Images are saved on your PC and are not part of this repository. If you would rather not use those sites, the Artwork folder button imports your own images by outfit ID.

## Build from source

You need Node.js LTS and Python 3.10 or newer.

```
npm install
npm test
npm start
```

The Python tests run with `python -I tests/test_costume_effects.py`, and the same for the other `tests/test_*.py` files.

## Credits

AI was used in some parts of the code and for debugging.

- Rivals-Swapper by nyakuoff, MIT. The appearance engine is fetched at a pinned revision and checked against its Git hashes. See `NOTICE.md`.
- Retoc by trumank, MIT.
- UAssetTool by X-zant, GPL-3.0. It is a modified fork of UAssetAPI.
- XzoundWave by X-zant, MIT.
- SpaceDepot's rivals-depot for the mapping list.

## Disclaimer

This adds mod files to your own PC and changes how the game looks and sounds. That can go against the game's terms of service, and your account could be actioned for it. You use it at your own risk. Only use assets you are allowed to use. The app changes visuals and sounds. It does not edit gameplay data such as damage, hitboxes or cooldowns.

## Licence

MIT. See `LICENSE`. The game, its assets and the third-party tools belong to their owners.
