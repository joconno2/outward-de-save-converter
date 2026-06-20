# Outward DE Save Converter

Converts classic Outward saves to Outward: Definitive Edition format, directly on the save files. No game launch, no BepInEx, no Wine.

## Why this exists

Outward DE keeps saves in a separate folder (`Outward_Defed/SaveGames/`) and a different file format, so the classic version's saves don't appear in DE. The official fix is the in-game **SaveMigrator** mod, which runs through BepInEx.

On Linux/Proton that doesn't work. BepInEx injects via a `winhttp.dll` proxy and UnityDoorstop. Under Proton the proxy loads and even redirects the Unity log, but Doorstop's Mono hook never fires, so the BepInEx preloader never runs and the in-game Migrate button never appears. Tested with both vanilla BepInEx 5.4.23 (Doorstop 4) and BepInExPack_Outward 5.4.19 (Doorstop 3). Same result.

This tool does the same conversion the mod does, but by editing the gzipped XML save files directly. Pure Python, runs natively on Linux.

## What it does

Per save instance:

- Moves town-stash chest contents into the character's DE personal stash (`<StashedItemList>`), rewriting each item's `<Hierarchy>` to point at the DE stash.
- Sums each town chest's silver into `<StashedMoney>`.
- Renames extensions: `.charc` / `.worldc` / `.mapc` / `.legacyc` -> `.defedc`, `.envc` -> `.deenvc`.

The game writes the remaining DE-only fields (DLC list, stash-loot flags) on first load.

It never modifies your classic saves. It works on a copy and writes the result into the DE folder. Existing DE saves are never overwritten.

## Usage

Needs Python 3 and `lxml`.

```sh
# Default Steam Proton install: autodetects both folders
python3 outward_de_save_converter.py

# Dry run first (writes to <DE>_DRYRUN instead of the real folder)
python3 outward_de_save_converter.py --dry-run

# Explicit paths
python3 outward_de_save_converter.py \
  --classic "/path/to/Outward/SaveGames" \
  --de "/path/to/Outward/Outward_Defed/SaveGames"
```

Back up your saves first anyway:

```sh
cp -r "/path/to/Outward/SaveGames" ~/outward_saves_backup
```

After running, launch the Definitive Edition. Your characters will be in the load list.

## Credits

The migration algorithm is ported from:

- [GymMed/OutwardSaveTransfer](https://github.com/GymMed/OutwardSaveTransfer)
- sinai-dev's SaveMigrator (Outward Thunderstore mod database)

All credit for working out the format and stash logic goes to them. This is a Linux-native reimplementation.

## License

MIT, see [LICENSE](LICENSE). Applies to this Python implementation. The upstream projects set their own terms.
