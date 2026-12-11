#!/usr/bin/env python3
"""v3c: category-membership photo seek for vehicles still missing after v3/v3b
review. A Commons file inside the vehicle's own category is strong subject
evidence; still apply quality rejects (models, drawings, interiors, wrecks).
Writes data/photo_backfill_v3c_2026-12-11.json for review.
"""
import asyncio
import json
import sys
import urllib.parse as up

sys.path.insert(0, "/home/hatch/workspace/war-thunder-mobile-bot")
sys.path.insert(0, "/home/hatch/workspace/war-thunder-mobile-bot/tools")
from bot import vehicles as veh
import photo_backfill_v2 as v2

OUT = "/home/hatch/workspace/war-thunder-mobile-bot/data/photo_backfill_v3c_2026-12-11.json"
SKIP = ("destroyed", "cockpit", "wreck", "capsized", "salvage", "damaged",
        "on fire", "sinking", "model kit", "toy", "funeral", "casualty",
        "memorial", "interior", "concept", "render", "cgi", "drawing",
        "painting", "scale model", "model of", "model at", "exhibition",
        "diagram", "profile", "library", "ceremony", "decommissioning",
        "collapsed", "crashed", "on board", "aboard", "skeleton", "mock",
        "insignia", "crest", "badge", "logo", "patch", "seal", "flag",
        "emblem", "coat of arms", "map", "stamp", "coin")

CATS = {
 "RakJPz II (HOT)": ["Raketenjagdpanzer 2", "Jaguar 1 (tank destroyer)"],
 "RakJPz 2 (HOT)": ["Raketenjagdpanzer 2", "Jaguar 1 (tank destroyer)"],
 "Pr. 885": ["Severodvinsk (submarine, 2010)", "Yasen-class submarines"],
 "Soviet missile submarine Pr.885": ["Severodvinsk (submarine, 2010)", "Yasen-class submarines"],
 "American missile cruiser USS Albany": ["USS Albany (CG-10)"],
 "JDS Asashio": ["Asashio (submarine, 1997)", "Asashio-class submarines (1997)"],
 "Begleitpanzer 57": ["Begleitpanzer 57 AIFSV"],
 "ItPsV 90": ["ItPsV 90", "Leopard 2 Marksman"],
 "VEAK 40": ["VEAK 40"],
 "HNLMS Karel Doorman missile frigate": ["HNLMS Karel Doorman (F827)", "Karel Doorman-class frigates"],
 "British missile submarine HMS Swiftsure": ["HMS Swiftsure (S126)"],
 "light cruiser “Maxim Gorky”": ["Maxim Gorky (ship, 1938)", "Maxim Gorky-class cruisers"],
 "IJN Kako": ["Kako (ship, 1925)"],
 "armored cruiser IJN Ikoma": ["Ikoma (ship, 1906)"],
 "IJN Ayanami": ["Ayanami (ship, 1929)"],
 "HMS Type 12": ["HMS Whitby (F36)", "Whitby-class frigates"],
 "Marlborough battleship": ["HMS Marlborough (ship, 1912)"],
 "Firecrest": ["Blackburn Firecrest"],
 "Z12 Erich Giese": ["Z12 Erich Giese (ship, 1937)"],
 "U-305 Type VII-Class": ["U-305 (submarine, 1942)"],
 "AMX-30 DCA": ["AMX-30 DCA"],
 "CV 90105": ["CV90105"],
 "Ru 251": ["Ru 251"],
 "Vickers Mk.7": ["Vickers Mk 7"],
 "TAM 2IP (Argentina)": ["TAM 2IP"],
 "WZ305": ["WZ305"],
 "AFT09": ["AFT-09", "AFT09"],
 "PGZ04A": ["PGZ-04A", "PGZ04A"],
 "AMX M4 (France)": ["AMX M4"],
 "T54E2": ["T54E2"],
 "C13 T90 (Italy)": ["C13 T90"],
 "R3 T106 FA (Italy)": ["R3 T106 FA"],
 "R3 T20 FA-HS": ["R3 T20 FA-HS"],
 "ZiS-43 (obtainable until tech tree update)": ["ZiS-43"],
 "SUB-I-II": ["SUB-I-II"],
 "WZ1001(E)LCT": ["WZ1001"],
 "Pvrbv 551": ["Pvrbv 551"],
 "Object 248": ["Object 248"],
 "Tandem MAI": ["Tandem MAI"],
 "J6K1": ["Kawanishi J6K"],
 "HMS Type 31": ["Type 31 frigate"],
 "MARS 15 (France)": ["MARS 15"],
 "Mars 15": ["MARS 15"],
 "ST-A1": ["ST-A1"],
 "ST-A2": ["ST-A2"],
 "ST-A3": ["ST-A3"],
 "Type 25 RCV (P)": ["Type 25 RCV"],
}


async def cat_members(cat):
    c = up.quote("Category:" + cat)
    url = ("https://commons.wikimedia.org/w/api.php?action=query&format=json"
           f"&generator=categorymembers&gcmtitle={c}&gcmtype=file&gcmlimit=30"
           "&prop=pageimages&pithumbsize=800")
    raw = await asyncio.to_thread(veh._api_download, url)
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except Exception:
        return []
    return list(((data.get("query") or {}).get("pages") or {}).values())


async def find(name):
    for cat in CATS[name]:
        pages = await cat_members(cat)
        cands = []
        for p in pages:
            title = p.get("title") or ""
            tl = title.lower()
            if any(k in tl for k in SKIP):
                continue
            if any(k in tl for k in v2._EXTRA_SKIP):
                continue
            thumb = (p.get("thumbnail") or {}).get("source")
            if not thumb:
                continue
            score = 0
            if tl.endswith((".jpg", ".jpeg")):
                score += 2
            if name == "Begleitpanzer 57" and tl.endswith(".png"):
                continue
            cands.append((score, thumb.split("?")[0], title, cat))
        if cands:
            cands.sort(reverse=True)
            _, photo, title, cat = cands[0]
            return photo, title, "category:" + cat
        await asyncio.sleep(0.3)
    return None


async def main():
    vehicles = veh.get_vehicles()
    by_name = {v["name"]: v for v in vehicles}
    results, misses = {}, []
    for name in CATS:
        v = by_name.get(name)
        if not v:
            misses.append(name + " (no vehicle)")
            continue
        r = await find(name)
        if r:
            photo, title, query = r
            results[v["id"]] = {"photo_url": photo, "photo_source": "commons",
                                "title": title, "query": query, "name": name}
            print(f"OK   {name} <- {title}", flush=True)
        else:
            misses.append(name)
            print(f"MISS {name}", flush=True)
    json.dump(results, open(OUT, "w"), ensure_ascii=False, indent=1)
    print(f"\nDONE: {len(results)} found, {len(misses)} missed")
    for m in misses:
        print("  miss:", m)


asyncio.run(main())
