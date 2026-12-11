#!/usr/bin/env python3
"""v3d: category-membership seek with corrected category names, one level of
subcategory recursion, category auto-discovery by core-token search, and
title-core scoring (prefer files whose title names the vehicle).
Writes data/photo_backfill_v3d_2026-12-11.json for review.
"""
import asyncio
import json
import sys
import urllib.parse as up

sys.path.insert(0, "/home/hatch/workspace/war-thunder-mobile-bot")
sys.path.insert(0, "/home/hatch/workspace/war-thunder-mobile-bot/tools")
from bot import vehicles as veh
import photo_backfill_v2 as v2

OUT = "/home/hatch/workspace/war-thunder-mobile-bot/data/photo_backfill_v3d_2026-12-11.json"
SKIP = ("destroyed", "cockpit", "wreck", "capsized", "salvage", "damaged",
        "on fire", "sinking", "model kit", "toy", "funeral", "casualty",
        "memorial", "interior", "concept", "render", "cgi", "drawing",
        "painting", "scale model", "model of", "model at", "exhibition",
        "diagram", "profile", "library", "ceremony", "decommissioning",
        "collapsed", "crashed", "on board", "aboard", "skeleton", "mock",
        "insignia", "crest", "badge", "logo", "patch", "seal", "flag",
        "emblem", "coat of arms", "stamp", "coin", "torpedo", "antenna")

# name -> (explicit categories, core tokens for title scoring / cat discovery)
T = {
 "RakJPz II (HOT)": (["Raketenjagdpanzer 2 at the Panzermuseum Munster", "Raketenjagdpanzer 2"], ["raketenjagdpanzer"]),
 "RakJPz 2 (HOT)": (["Raketenjagdpanzer 2 at the Panzermuseum Munster", "Raketenjagdpanzer 2"], ["raketenjagdpanzer"]),
 "Pr. 885": (["K-560 Severodvinsk (submarine, 2014)", "Graney class submarines"], ["severodvinsk", "k560", "yasen", "graney"]),
 "Soviet missile submarine Pr.885": (["K-560 Severodvinsk (submarine, 2014)", "Graney class submarines"], ["severodvinsk", "k560", "yasen", "graney"]),
 "American missile cruiser USS Albany": (["USS Albany (CA-123)"], ["albany", "cg10"]),
 "JDS Asashio": (["JS Asashio (SS-589)"], ["asashio"]),
 "Begleitpanzer 57": (["Begleitpanzer 57 AIFSV", "Armored Infantry Fire Support Vehicle"], ["begleitpanzer", "aifsv"]),
 "VEAK 40": ([], ["veak"]),
 "HNLMS Karel Doorman missile frigate": (["F827 Hr.Ms. Karel Doorman (ship, 1991)", "F827 Karel Doorman (ship, 1991)"], ["kareldoorman", "f827"]),
 "British missile submarine HMS Swiftsure": ([], ["swiftsure"]),
 "light cruiser “Maxim Gorky”": (["Maksim Gor'kiy (ship, 1938)", "Maxim Gorky-class cruisers"], ["maksimgorkiy", "maximgorky", "gorky"]),
 "IJN Kako": (["Kako (ship, 1926)"], ["kako"]),
 "armored cruiser IJN Ikoma": ([], ["ikoma"]),
 "IJN Ayanami": ([], ["ayanami"]),
 "HMS Type 12": ([], ["whitby", "type12"]),
 "Marlborough battleship": (["HMS Marlborough (ship, 1912)"], ["marlborough"]),
 "Z12 Erich Giese": ([], ["erichgiese", "z12"]),
 "U-305 Type VII-Class": ([], ["u305"]),
 "AMX-30 DCA": ([], ["amx30dca", "amx30"]),
 "CV 90105": ([], ["cv90105", "cv90"]),
 "Ru 251": (["Spähpanzer Ru 251"], ["ru251"]),
 "Vickers Mk.7": ([], ["vickersmk7", "vickers"]),
 "TAM 2IP (Argentina)": ([], ["tam2ip", "tam"]),
 "WZ305": ([], ["wz305"]),
 "AFT09": ([], ["aft09", "aft-09"]),
 "PGZ04A": ([], ["pgz04a", "pgz-04a"]),
 "AMX M4 (France)": ([], ["amxm4"]),
 "T54E2": ([], ["t54e2"]),
 "C13 T90 (Italy)": ([], ["c13t90", "c13"]),
 "R3 T106 FA (Italy)": ([], ["t106", "r3"]),
 "R3 T20 FA-HS": ([], ["t20", "r3"]),
 "ZiS-43 (obtainable until tech tree update)": ([], ["zis43"]),
 "SUB-I-II": ([], ["subiii", "sub-i-ii"]),
 "WZ1001(E)LCT": ([], ["wz1001"]),
 "Pvrbv 551": ([], ["pvrbv"]),
 "Object 248": ([], ["object248"]),
 "Tandem MAI": ([], ["tandemmai", "tandem"]),
 "HMS Type 31": ([], ["type31", "venturer"]),
 "MARS 15 (France)": ([], ["mars15"]),
 "Mars 15": ([], ["mars15"]),
 "ST-A1": ([], ["sta1"]),
 "ST-A2": ([], ["sta2"]),
 "ST-A3": ([], ["sta3"]),
}


async def api(url):
    raw = await asyncio.to_thread(veh._api_download, url)
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except Exception:
        return {}


async def cat_files(cat, depth=0):
    c = up.quote("Category:" + cat)
    d = await api("https://commons.wikimedia.org/w/api.php?action=query&format=json"
                  f"&generator=categorymembers&gcmtitle={c}&gcmtype=file&gcmlimit=40"
                  "&prop=pageimages&pithumbsize=800")
    pages = list(((d.get("query") or {}).get("pages") or {}).values())
    if depth == 0:
        d2 = await api("https://commons.wikimedia.org/w/api.php?action=query&format=json"
                       f"&list=categorymembers&cmtitle={c}&cmtype=subcat&cmlimit=20")
        for sub in (d2.get("query") or {}).get("categorymembers", []):
            subname = sub["title"].split(":", 1)[-1]
            pages += await cat_files(subname, depth=1)
    return pages


async def discover_cats(core_query, cores):
    d = await api("https://commons.wikimedia.org/w/api.php?action=query&format=json"
                  "&list=search&srsearch=" + up.quote(core_query) + "&srnamespace=14&srlimit=8")
    out = []
    for x in (d.get("query") or {}).get("search", []):
        name = x["title"].split(":", 1)[-1]
        nu = v2.unorm(name)
        if any(v2.unorm(c) in nu for c in cores):
            out.append(name)
    return out


async def find(name):
    cats, cores = T[name]
    if not cats:
        cats = await discover_cats(cores[0], cores)
    best = None
    for cat in cats:
        pages = await cat_files(cat)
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
            tu = v2.unorm(title)
            score = 0
            if any(v2.unorm(c) in tu for c in cores):
                score += 5
            if tl.endswith((".jpg", ".jpeg")):
                score += 2
            if name == "Begleitpanzer 57" and tl.endswith(".png"):
                continue
            if name == "American missile cruiser USS Albany" and "ca123" in tu and "cg10" not in tu:
                score -= 3
            cand = (score, thumb.split("?")[0], title, "category:" + cat)
            if best is None or cand[0] > best[0]:
                best = cand
        await asyncio.sleep(0.3)
    if best:
        return best[1], best[2], best[3]
    return None


async def main():
    vehicles = veh.get_vehicles()
    by_name = {v["name"]: v for v in vehicles}
    results, misses = {}, []
    for name in T:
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
