#!/usr/bin/env python3
"""v3b: targeted re-seek for vehicles whose v3 match was dropped in review
(wrong subject/model/drawing) plus v3 misses. Stricter acceptance:
- primary must-groups match on TITLE tokens (1-3 token concatenations);
  long tokens (>=6 chars) may substring-match.
- per-vehicle reject tokens; global quality rejects (models, drawings,
  interiors, ceremonies, wrecks, onboard shots for exterior seeks).
- naval ship-word may come from title or categories.
Writes data/photo_backfill_v3b_2026-12-11.json for review.
"""
import asyncio
import json
import re
import sys

sys.path.insert(0, "/home/hatch/workspace/war-thunder-mobile-bot")
sys.path.insert(0, "/home/hatch/workspace/war-thunder-mobile-bot/tools")
from bot import vehicles as veh
import photo_backfill_v2 as v2

OUT = "/home/hatch/workspace/war-thunder-mobile-bot/data/photo_backfill_v3b_2026-12-11.json"
SKIP = ("destroyed", "cockpit", "wreck", "capsized", "salvage", "damaged",
        "on fire", "sinking", "model kit", "toy", "funeral", "casualty",
        "memorial", "interior", "concept", "render", "cgi", "drawing",
        "painting", "scale model", "model of", "model at", "exhibition",
        "diagram", "profile", "library", "ceremony", "decommissioning",
        "collapsed", "crashed", "on board", "aboard", "crew of", "skeleton",
        "gerippe", "mock-up", "mockup")
SHIP_WORDS = ("ship", "battleship", "cruiser", "destroyer", "frigate",
              "submarine", "corvette", "carrier", "dreadnought", "uboat",
              "boat", "naval", "navy", "hms", "uss", "ijn", "jds", "hnlms",
              "sms", "vessel", "class")

# name -> (queries, must-groups, reject-tokens)
C = {
 "RakJPz II (HOT)": (["intitle:Raketenjagdpanzer", "Raketenjagdpanzer 2 HOT Jaguar"],
    [["raketenjagdpanzer", "rakjpz"]], ["bo105", "hubschrauber", "helicopter"]),
 "RakJPz 2 (HOT)": (["intitle:Raketenjagdpanzer", "Raketenjagdpanzer 2 HOT Jaguar"],
    [["raketenjagdpanzer", "rakjpz"]], ["bo105", "hubschrauber", "helicopter"]),
 "Su-2 MV-5": (["intitle:Su-2 Sukhoi", "Sukhoi Su-2 bomber 1940"],
    [["su2"], ["sukhoi", "bomber", "soviet"]], ["su27", "su30", "an124", "airshow"]),
 "Ki-21-Ia": (["intitle:Ki-21", "Mitsubishi Ki-21 Sally bomber"],
    [["ki21"]], ["collapsed", "wreck"]),
 "Type VII-class": (["intitle:Type VII submarine", "German Type VII U-boat"],
    [["typevii"], ["uboat", "submarine", "u-boot"]], ["flak", "37mm"]),
 "Pr. 885": (["intitle:Severodvinsk submarine", "Yasen class submarine K-560"],
    [["yasen", "severodvinsk", "k560"]], ["model"]),
 "Soviet missile submarine Pr.885": (["intitle:Severodvinsk submarine", "Yasen class submarine K-560"],
    [["yasen", "severodvinsk", "k560"]], ["model"]),
 "Pr. 971": (["intitle:Akula submarine", "Project 971 Akula submarine Pantera"],
    [["akula", "971"]], ["typhoon", "941"]),
 "Pr. 971 nuclear-powered submarine": (["intitle:Akula submarine", "Project 971 Akula submarine Pantera"],
    [["akula", "971"]], ["typhoon", "941"]),
 "HMS Type 21": (["intitle:HMS Amazon F169", "Type 21 frigate HMS Amazon"],
    [["amazon", "type21"], ["frigate", "f169"]], ["sloop", "1865", "1866"]),
 "HMS Type 21 missile frigate": (["intitle:HMS Amazon F169", "Type 21 frigate HMS Amazon"],
    [["amazon", "type21"], ["frigate", "f169"]], ["sloop", "1865", "1866"]),
 "HMS Type 12I missile frigate": (["intitle:HMS Leander F109", "Leander class frigate F109"],
    [["leander"], ["frigate", "f109"]], ["cruiser", "1945"]),
 "HNLMS Karel Doorman missile frigate": (["intitle:Karel Doorman F827", "HNLMS Karel Doorman frigate F827"],
    [["kareldoorman"], ["f827", "frigate"]], ["a833", "supportship", "joint"]),
 "British missile submarine HMS Swiftsure": (["intitle:HMS Swiftsure S126", "Swiftsure submarine S126"],
    [["swiftsure"], ["submarine", "s126"]], ["model"]),
 "American missile cruiser USS Albany": (["intitle:USS Albany CG-10", "USS Albany cruiser underway"],
    [["albany"], ["cruiser", "cg10"]], ["library", "aboard"]),
 "JDS Asashio": (["intitle:Asashio SS-589", "JS Asashio submarine"],
    [["asashio"]], ["harushio"]),
 "“Novorossiysk”": (["intitle:Novorossiysk battleship", "Giulio Cesare Novorossiysk battleship"],
    [["novorossiysk", "giuliocesare"], ["battleship"]], ["kutuzov", "cruiser"]),
 "VEAK 40": (["intitle:VEAK 40", "VEAK 40 anti-aircraft tank Sweden"],
    [["veak"]], ["koe", "cow"]),
 "ItPsV 90": (["intitle:ItPsV 90", "ItPsV 90 Leopard Marksman Finland"],
    [["itpsv"]], ["chieftain"]),
 "USS Long Beach nuclear-powered missile cruiser": (["intitle:USS Long Beach CGN-9 underway", "USS Long Beach cruiser 1961"],
    [["longbeach"], ["cruiser", "cgn9", "cgn"]], ["asroc", "aboard", "missilelaunch"]),
 "USS Bunker Hill missile cruiser": (["intitle:USS Bunker Hill CG-52 underway", "USS Bunker Hill cruiser sea"],
    [["bunkerhill"], ["cruiser", "cg52"]], ["ceremony", "crew", "decommissioning"]),
 "Pr. 1144": (["intitle:Pyotr Velikiy", "Pyotr Velikiy cruiser underway"],
    [["pyotrvelikiy", "peterthegreat", "kirov"]], ["onboard", "on board", "aboard"]),
 "Pr. 1144 nuclear-powered cruiser": (["intitle:Pyotr Velikiy", "Pyotr Velikiy cruiser underway"],
    [["pyotrvelikiy", "peterthegreat", "kirov"]], ["onboard", "on board", "aboard"]),
 "Ki-67-I Ko": (["intitle:Ki-67 Hiryu", "Mitsubishi Ki-67 bomber wartime"],
    [["ki67"]], ["model", "120th", "scale"]),
 "Ki-67-I otsu": (["intitle:Ki-67 Hiryu", "Mitsubishi Ki-67 bomber wartime"],
    [["ki67"]], ["model", "120th", "scale"]),
 "P-47M-1-RE": (["intitle:P-47M", "P-47M Thunderbolt flying"],
    [["p47m"]], ["gerippe", "skeleton", "frame", "restoration"]),
 "Type K-class": (["intitle:K-21 submarine", "K-21 submarine Severomorsk museum"],
    [["k21"], ["submarine"]], ["k219", "yankee", "667"]),
 "Pr. 11352": (["intitle:Krivak frigate", "Krivak class frigate underway"],
    [["krivak", "1135"]], ["il38", "ilyushin", "fliesover"]),
 "Pr. 11352 missile patrol ship": (["intitle:Krivak frigate", "Krivak class frigate underway"],
    [["krivak", "1135"]], ["il38", "ilyushin", "fliesover"]),
 "R3 T106 FA (Italy)": (["intitle:R3 T106", "OTO R3 T106 FA recoilless"],
    [["t106"], ["r3", "oto"]], ["bus", "nwfb", "hongkong"]),
 "Begleitpanzer 57": (["intitle:Begleitpanzer 57", "Begleitpanzer 57 prototype photo"],
    [["begleitpanzer"]], ["side", "drawing", "profile"]),
 "MARS 15 (France)": (["intitle:MARS 15 tank", "Creusot Loire MARS 15"],
    [["mars15"], ["tank", "creusot", "armoured", "armored"]], ["champdemars", "people", "paris"]),
 "Mars 15": (["intitle:MARS 15 tank", "Creusot Loire MARS 15"],
    [["mars15"], ["tank", "creusot", "armoured", "armored"]], ["champdemars", "people", "paris"]),
 # ---- v3 misses, retry ----
 "AMX M4 (France)": (["intitle:AMX M4", "AMX M4 prototype tank 1949"],
    [["amxm4"]], []),
 "T54E2": (["intitle:T54E2", "T54E2 tank Aberdeen"],
    [["t54e2"]], []),
 "Vickers Mk.7": (["intitle:Vickers Mk 7", "Vickers Mk.7 main battle tank"],
    [["vickersmk7"]], []),
 "Pz. IV F1 (obtainable until tech tree update)": (["intitle:Panzer IV Ausf F1", "Panzerkampfwagen IV F1 tank"],
    [["panzeriv", "pzkpfwiv", "panzerkampfwageniv"], ["f1", "ausff"]], []),
 "Ru 251": (["intitle:Ru 251", "Spahpanzer Ru 251 museum"],
    [["ru251"]], []),
 "C13 T90 (Italy)": (["intitle:C13 T90", "OTO Melara C13 T90"],
    [["c13"], ["t90"]], []),
 "TAM 2IP (Argentina)": (["intitle:TAM 2IP", "TAM 2IP tank Argentina"],
    [["tam2ip"]], []),
 "ZiS-43 (obtainable until tech tree update)": (["intitle:ZiS-43", "ZiS-43 self-propelled gun"],
    [["zis43"]], []),
 "PLZ83": (["intitle:PLZ83", "intitle:PLZ-83", "Type 83 SPH China artillery"],
    [["plz83", "type83"]], []),
 "PLZ83-130": (["intitle:PLZ83", "intitle:PLZ-83"],
    [["plz83", "type83"]], []),
 "WZ305": (["intitle:WZ305", "WZ305 anti-aircraft China"],
    [["wz305"]], []),
 "AFT09": (["intitle:AFT09", "AFT09 anti-tank missile China"],
    [["aft09"]], []),
 "PGZ04A": (["intitle:PGZ04A", "PGZ-04A anti-aircraft"],
    [["pgz04a"]], []),
 "WZ1001(E)LCT": (["intitle:WZ1001", "WZ1001 tank China"],
    [["wz1001"]], []),
 "SUB-I-II": (["intitle:SUB-I-II", "SUB-I-II armored vehicle Japan"],
    [["subiii"]], []),
 "ST-A1": (["intitle:ST-A1 tank", "ST-A1 Type 61 prototype"],
    [["sta1"]], []),
 "ST-A2": (["intitle:ST-A2 tank", "ST-A2 Type 61 prototype"],
    [["sta2"]], []),
 "ST-A3": (["intitle:ST-A3 tank", "ST-A3 Type 61 prototype"],
    [["sta3"]], []),
 "Type 25 RCV (P)": (["intitle:Type 25 RCV", "Type 25 reconnaissance combat vehicle"],
    [["type25"], ["rcv", "reconnaissance"]], []),
 "Tandem MAI": (["intitle:Tandem MAI", "Tandem MAI fighter"],
    [["tandemmai"]], []),
 "J6K1": (["intitle:J6K1", "Kawanishi J6K1 Jinpuu"],
    [["j6k1"]], []),
 "Firecrest": (["intitle:Firecrest Blackburn", "Blackburn B-48 Firecrest"],
    [["firecrest"]], []),
 "Z12 Erich Giese": (["intitle:Erich Giese", "German destroyer Z12 Erich Giese"],
    [["erichgiese", "z12"]], []),
 "U-305 Type VII-Class": (["intitle:U-305", "U-305 submarine Type VII"],
    [["u305"]], []),
 "IJN Ayanami": (["intitle:Ayanami destroyer 1929", "Japanese destroyer Ayanami Fubuki"],
    [["ayanami"], ["destroyer", "fubuki"]], ["dd103", "murasame"]),
 "HMS Type 12": (["intitle:HMS Whitby F36", "Whitby class frigate Type 12"],
    [["whitby"], ["frigate", "f36", "type12"]], []),
 "HMS Type 31": (["intitle:Type 31 frigate", "HMS Venturer Type 31 frigate"],
    [["type31"], ["frigate"]], ["concept", "render", "cgi"]),
 "light cruiser “Maxim Gorky”": (["intitle:Maxim Gorky cruiser", "Soviet cruiser Maxim Gorky 1940"],
    [["maximgorky"], ["cruiser"]], []),
 "armored cruiser IJN Ikoma": (["intitle:Ikoma cruiser", "Japanese armored cruiser Ikoma"],
    [["ikoma"], ["cruiser"]], []),
 "AMX-30 DCA": (["intitle:AMX-30 DCA", "AMX-30 DCA anti-aircraft"],
    [["amx30"], ["dca"]], []),
 "R3 T20 FA-HS": (["intitle:R3 T20", "OTO R3 T20 FA-HS"],
    [["t20"], ["r3"]], []),
 "IJN Kako": (["intitle:Kako cruiser", "Japanese cruiser Kako Furutaka"],
    [["kako"], ["cruiser", "furutaka"]], []),
 "CV 90105": (["intitle:CV90105", "CV90 105 tank Sweden"],
    [["cv90"], ["105"]], []),
 "Pvrbv 551": (["intitle:Pvrbv 551", "Pvrbv 551 Sweden anti-tank"],
    [["pvrbv"]], []),
 "Marlborough battleship": (["intitle:HMS Marlborough battleship", "HMS Marlborough 1912 battleship"],
    [["marlborough"], ["battleship"]], []),
 "Object 248": (["intitle:Object 248", "Object 248 tank IS"],
    [["object248"]], []),
}


def token_set(title):
    toks = [v2.unorm(t) for t in re.split(r"[^A-Za-z0-9]+", title) if t]
    s = set(toks)
    for n in (2, 3):
        for i in range(len(toks) - n + 1):
            s.add("".join(toks[i:i + n]))
    return s


def group_ok(groups, title):
    ts = token_set(title)
    tu = v2.unorm(title)
    for g in groups:
        ok = False
        for a in g:
            au = v2.unorm(a)
            if au in ts or (len(au) >= 6 and au in tu):
                ok = True
                break
        if not ok:
            return False
    return True


async def commons_search2(query):
    import urllib.parse as up
    q = up.quote(query)
    url = ("https://commons.wikimedia.org/w/api.php?action=query&format=json"
           f"&generator=search&gsrsearch={q}%20filetype:bitmap&gsrnamespace=6"
           "&gsrlimit=20&prop=pageimages|categories&pithumbsize=800&cllimit=20")
    raw = await asyncio.to_thread(veh._api_download, url)
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except Exception:
        return []
    return list(((data.get("query") or {}).get("pages") or {}).values())


async def find(name, branch):
    queries, groups, rejects = C[name]
    wrong = veh._COMMONS_WRONG_BRANCH.get(branch, ())
    for query in queries:
        pages = await commons_search2(query)
        for p in pages:
            title = p.get("title") or ""
            tl = title.lower()
            tu = v2.unorm(title)
            if any(k in tl for k in veh._COMMONS_SKIP):
                continue
            if any(k in tl for k in v2._EXTRA_SKIP):
                continue
            if any(k in tl for k in SKIP):
                continue
            if any(w in tl for w in wrong):
                continue
            if any(v2.unorm(r) in tu for r in rejects):
                continue
            if not group_ok(groups, title):
                continue
            cats = " ".join(c.get("title", "") for c in (p.get("categories") or []))
            cu = v2.unorm(title + " " + cats)
            if branch == "naval" and not any(s in cu for s in SHIP_WORDS):
                continue
            thumb = (p.get("thumbnail") or {}).get("source")
            if thumb:
                return thumb.split("?")[0], title, query
        await asyncio.sleep(0.4)
    return None


async def main():
    vehicles = veh.get_vehicles()
    by_name = {v["name"]: v for v in vehicles}
    results, misses = {}, []
    for name in C:
        v = by_name.get(name)
        if not v:
            misses.append(name + " (no vehicle)")
            continue
        r = await find(name, v.get("branch", ""))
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
