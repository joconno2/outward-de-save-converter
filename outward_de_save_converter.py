#!/usr/bin/env python3
"""Convert classic Outward saves to Outward: Definitive Edition format.

A native, no-dependencies-on-the-game converter. The official migration runs
in-game through SaveMigrator (a BepInEx plugin), but BepInEx's winhttp/Doorstop
injection does not work under Proton/Wine, so Linux players can't use it. This
does the same conversion by editing the save files directly.

Algorithm ported from:
  - GymMed/OutwardSaveTransfer  (https://github.com/GymMed/OutwardSaveTransfer)
  - sinai-dev/SaveMigrator      (Thunderstore Outward mod database)

What it does per save instance:
  - Moves town-stash chest contents into the character's DE personal stash
    (<StashedItemList>), rewriting each item's <Hierarchy> to the DE stash.
  - Sums each town chest's silver into <StashedMoney>.
  - Renames file extensions: .charc/.worldc/.mapc/.legacyc -> .defedc, .envc -> .deenvc
The game fills in the remaining DE-only fields (DLCs, stash-loot flags) on load.

Saves are gzipped UTF-8 XML. The classic and DE schemas are nearly identical;
the converter never touches the original classic saves, only a working copy.
"""
import argparse
import gzip
import os
import re
import shutil
import sys
from lxml import etree

XSI = "http://www.w3.org/2001/XMLSchema-instance"

# Town stash area -> the chest item UID used in that area's environment file.
STASH_AREA_TO_UID = {
    "Berg":             "ImqRiGAT80aE2WtUHfdcMw",
    "CierzoNewTerrain": "ImqRiGAT80aE2WtUHfdcMw",
    "Levant":           "ZbPXNsPvlUeQVJRks3zBzg",
    "Monsoon":          "ImqRiGAT80aE2WtUHfdcMw",
    "Harmattan":        "ImqRiGAT80aE2WtUHfdcMw",
    "NewSirocco":       "IqUugGqBBkaOcQdRmhnMng",
}

EXT_MAP = {".envc": ".deenvc", ".charc": ".defedc", ".legacyc": ".defedc",
           ".mapc": ".defedc", ".worldc": ".defedc"}


def read_gz_xml(path):
    with gzip.open(path, "rb") as f:
        return etree.fromstring(f.read())


def write_gz_xml(path, root):
    body = etree.tostring(root, xml_declaration=True, encoding="utf-8")
    with gzip.open(path, "wb") as f:
        f.write(body)


def hierarchy_content(sync):
    m = re.search(r"<Hierarchy>(.*?)</Hierarchy>", sync, re.S)
    return m.group(1) if m else None


def fix_hierarchy(sync, char_uid):
    return re.sub(r"(<Hierarchy>).*?(</Hierarchy>)",
                  lambda m: m.group(1) + "1Stash_" + char_uid + ";40" + m.group(2),
                  sync, count=1, flags=re.S)


def extract_chest_silver(sync):
    m = re.search(r"TreasureChestContainedSilver/(\d+);", sync)
    return int(m.group(1)) if m else 0


def node_text(parent, tag):
    el = parent.find(tag)
    return el.text if el is not None else None


def process_instance(folder, log):
    char_path = next((os.path.join(folder, fn) for fn in os.listdir(folder)
                      if fn.lower() == "char0.charc"), None)
    if not char_path:
        log(f"  ! no Char0.charc in {folder}, skipping")
        return

    char_root = read_gz_xml(char_path)
    psave = char_root.find("PSave")
    if psave is None:
        log("  ! no PSave node, skipping")
        return
    char_uid = node_text(psave, "UID")
    name = node_text(psave, "Name")

    stashed_money = 0
    stashed_items = []
    files_in = {fn.lower(): fn for fn in os.listdir(folder)}

    for area, stash_uid in STASH_AREA_TO_UID.items():
        envname = files_in.get(f"{area.lower()}.envc")
        if not envname:
            continue
        envpath = os.path.join(folder, envname)
        env_root = read_gz_xml(envpath)
        itemlist = env_root.find("ItemList")
        if itemlist is None:
            continue
        removed = 0
        for item in list(itemlist.findall("BasicSaveData")):
            ident_el = item.find("Identifier")
            sync_el = item.find("SyncData")
            ident = ident_el.text if ident_el is not None else None
            sync = sync_el.text if sync_el is not None else None
            if ident == stash_uid:
                if sync:
                    stashed_money += extract_chest_silver(sync)
                continue
            if sync and "<Hierarchy>" in sync:
                hc = hierarchy_content(sync)
                if hc and stash_uid in hc:
                    stashed_items.append((ident, fix_hierarchy(sync, char_uid)))
                    itemlist.remove(item)
                    removed += 1
        write_gz_xml(envpath, env_root)
        if removed:
            log(f"  {area}: moved {removed} item(s) to stash")

    sm = etree.SubElement(psave, "StashedMoney")
    sm.text = str(stashed_money)

    sil = char_root.find("StashedItemList")
    if sil is None:
        sil = etree.SubElement(char_root, "StashedItemList")
    for ident, sync in stashed_items:
        bsd = etree.SubElement(sil, "BasicSaveData")
        idel = etree.SubElement(bsd, "Identifier")
        idel.set(f"{{{XSI}}}type", "xsd:string")
        idel.text = ident
        sdel = etree.SubElement(bsd, "SyncData")
        sdel.text = sync

    write_gz_xml(char_path, char_root)
    log(f"  char '{name}' ({char_uid}): {len(stashed_items)} stashed items, {stashed_money} silver")


def fix_extensions(folder):
    for fn in os.listdir(folder):
        base, ext = os.path.splitext(fn)
        new_ext = EXT_MAP.get(ext)
        if new_ext:
            os.rename(os.path.join(folder, fn), os.path.join(folder, base + new_ext))


def autodetect():
    """Return (classic_savegames, de_savegames) for a default Steam Proton install, or (None, None)."""
    base = os.path.expanduser(
        "~/.local/share/Steam/steamapps/common/Outward")
    classic = os.path.join(base, "SaveGames")
    de = os.path.join(base, "Outward_Defed", "SaveGames")
    if os.path.isdir(classic) and os.path.isdir(os.path.dirname(de)):
        return classic, de
    return None, None


def main():
    ap = argparse.ArgumentParser(description="Convert classic Outward saves to Definitive Edition.")
    ap.add_argument("--classic", help="path to classic Outward/SaveGames")
    ap.add_argument("--de", help="path to Outward_Defed/SaveGames")
    ap.add_argument("--dry-run", action="store_true", help="convert to <de>_DRYRUN instead of the real DE folder")
    args = ap.parse_args()

    classic, de = args.classic, args.de
    if not classic or not de:
        ad_classic, ad_de = autodetect()
        classic = classic or ad_classic
        de = de or ad_de
    if not classic or not de:
        ap.error("could not autodetect save folders; pass --classic and --de")

    if not os.path.isdir(classic):
        ap.error(f"classic SaveGames not found: {classic}")

    if args.dry_run:
        de = de.rstrip("/") + "_DRYRUN"

    log = lambda m: print(m, flush=True)
    log(f"Classic: {classic}")
    log(f"DE:      {de}")

    tmp = classic.rstrip("/") + "_MIGRATE_TMP"
    if os.path.exists(tmp):
        shutil.rmtree(tmp)
    shutil.copytree(classic, tmp)

    for steam_id in os.listdir(tmp):
        steam_dir = os.path.join(tmp, steam_id)
        if not os.path.isdir(steam_dir):
            continue
        for save_folder in os.listdir(steam_dir):
            if "Save_" not in save_folder:
                continue
            save_dir = os.path.join(steam_dir, save_folder)
            log(f"\nSave {save_folder}:")
            for inst in os.listdir(save_dir):
                inst_dir = os.path.join(save_dir, inst)
                if not os.path.isdir(inst_dir):
                    continue
                process_instance(inst_dir, log)
                fix_extensions(inst_dir)

    log("\nDeploying to DE SaveGames (existing DE saves are never overwritten)...")
    os.makedirs(de, exist_ok=True)
    for steam_id in os.listdir(tmp):
        src_steam = os.path.join(tmp, steam_id)
        dst_steam = os.path.join(de, steam_id)
        os.makedirs(dst_steam, exist_ok=True)
        for save_folder in os.listdir(src_steam):
            src = os.path.join(src_steam, save_folder)
            dst = os.path.join(dst_steam, save_folder)
            if os.path.exists(dst):
                log(f"  skip existing: {save_folder}")
                continue
            shutil.copytree(src, dst)
            log(f"  deployed: {save_folder}")

    shutil.rmtree(tmp)
    log("\nDone.")


if __name__ == "__main__":
    main()
