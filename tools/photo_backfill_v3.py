#!/usr/bin/env python3
"""v3 photo backfill: curated queries for the 150 vehicles still missing photos
after v2. Same strict philosophy: a Commons file is accepted only if its title
satisfies every must-group (alternatives within a group), passes the skip /
wrong-branch filters, and (naval) contains a ship word. Writes
/tmp/photo_backfill_v3.json for review; merge separately.
"""
import asyncio
import json
import sys

sys.path.insert(0, "/home/hatch/workspace/war-thunder-mobile-bot")
sys.path.insert(0, "/home/hatch/workspace/war-thunder-mobile-bot/tools")
from bot import vehicles as veh
import photo_backfill_v2 as v2

OUT = "/home/hatch/workspace/war-thunder-mobile-bot/data/photo_backfill_v3_2026-12-11.json"
SKIP_WORDS = ("destroyed", "cockpit", "wreck", "capsized", "salvage",
              "damaged", "on fire", "sinking", "model kit", "toy",
              "funeral", "casualty", "memorial", "interior", "concept",
              "render", "cgi", "drawing", "painting")
SHIP_WORDS = ("ship", "battleship", "cruiser", "destroyer", "frigate",
              "submarine", "corvette", "carrier", "dreadnought", "uboat",
              "boat", "naval", "navy", "hms", "uss", "ijn", "jds", "hnlms",
              "sms", "vessel", "class")
TANK_WORDS = ("tank", "armoured", "armored", "ifv", "infantry", "spz",
              "vehicle", "panzer", "howitzer", "spg", "carrier")

# name -> list of (query, [must-groups]) ; each group = alternatives (unorm'd)
C = {
 # ---- tanks ----
 "AEC AA (United Kingdom)": [("AEC armoured car", [["aec"], ["armoured", "armored"]])],
 "AMX M4 (France)": [("AMX M4 tank", [["amxm4"]])],
 "T54E2": [("T54E2 tank", [["t54e2"]])],
 "T32E1": [("T32E1 tank", [["t32e1"]]), ("T32 heavy tank", [["t32"], ["tank"]])],
 "MARS 15 (France)": [("MARS 15 tank", [["mars15"]])],
 "Mars 15": [("MARS 15 tank", [["mars15"]])],
 "M60A2": [("M60A2 tank", [["m60a2"]])],
 "Vextra 105 (France)": [("Vextra 105", [["vextra"]])],
 "XM975": [("XM975 Roland", [["xm975"]])],
 "Vickers Mk.7": [("Vickers Mk 7 tank", [["vickersmk7", "vickersmk.7"]])],
 "Pz. IV F1 (obtainable until tech tree update)": [
     ("Panzer IV Ausf F1", [["panzeriv", "pzkpfwiv", "panzerkampfwageniv"], ["f1", "ausff"]])],
 "Sd. Kfz. 251/21": [("Sd.Kfz. 251/21", [["25121", "251/21"]]),
                     ("Sd Kfz 251 halftrack", [["sdkfz251", "251"], ["halftrack", "sdkfz"]])],
 "Ru 251": [("Ru 251 Spahpanzer", [["ru251"]])],
 "C13 T90 (Italy)": [("C13 T90", [["c13t90", "t90"], ["c13"]])],
 "R3 T106 FA (Italy)": [("R3 T106 FA", [["t106"]])],
 "R3 T20 FA-HS": [("R3 T20 FA-HS", [["t20"], ["r3"]])],
 "RakJPz II (HOT)": [("Raketenjagdpanzer HOT", [["raketenjagdpanzer", "rakjpz"]])],
 "RakJPz 2 (HOT)": [("Raketenjagdpanzer HOT", [["raketenjagdpanzer", "rakjpz"]])],
 "Begleitpanzer 57": [("Begleitpanzer 57 AIFSV", [["begleitpanzer", "aifsv"]])],
 "TAM 2IP (Argentina)": [("TAM 2IP tank", [["tam2ip"]])],
 "Puma VJTF": [("Puma IFV VJTF", [["puma"], ["vjtf", "ifv", "infantry", "spz"]]),
               ("SPz Puma infantry fighting vehicle", [["puma"], ["ifv", "infantry", "spz"]])],
 "ZiS-12 (94-KM) (obtainable until tech tree update)": [("ZiS-12 94-KM", [["zis12"]])],
 "ZiS-43 (obtainable until tech tree update)": [("ZiS-43", [["zis43"]])],
 "PLZ83": [("PLZ83 howitzer", [["plz83"]]), ("Type 83 self-propelled howitzer China", [["plz83", "type83"], ["howitzer"]])],
 "PLZ83-130": [("PLZ83-130", [["plz83"]]), ("Type 83 self-propelled howitzer China", [["plz83", "type83"], ["howitzer"]])],
 "WZ305": [("WZ305", [["wz305"]])],
 "PTL02": [("PTL02", [["ptl02"]])],
 "AFT09": [("AFT09", [["aft09"]])],
 "PGZ04A": [("PGZ04A", [["pgz04a"]])],
 "WZ1001(E)LCT": [("WZ1001 tank", [["wz1001"]])],
 "Na-To": [("Type 5 Na-To tank destroyer", [["nato"], ["tank", "type5", "spg"]])],
 "SUB-I-II": [("SUB-I-II APC", [["subiii", "subiii"]])],
 "ST-A1": [("ST-A1 tank", [["sta1"], ["tank", "type61"]])],
 "ST-A2": [("ST-A2 tank", [["sta2"], ["tank", "type61"]])],
 "ST-A3": [("ST-A3 tank", [["sta3"], ["tank", "type61"]])],
 "Ho-Ri Prototype": [("Ho-Ri tank destroyer", [["hori"], ["tank", "spg", "type5"]])],
 "Ho-Ri Production": [("Ho-Ri tank destroyer", [["hori"], ["tank", "spg", "type5"]])],
 "Type 60 SPRG (C)": [("Type 60 SPRG recoilless", [["type60"], ["sprg", "recoilless"]])],
 "Type 75 SPH": [("Type 75 self-propelled howitzer", [["type75"], ["howitzer", "sph"]])],
 "Type 25 RCV (P)": [("Type 25 RCV reconnaissance", [["type25"], ["rcv", "reconnaissance"]])],
 "AMX-32 105": [("AMX-32 tank", [["amx32"]])],
 "AMX-30 DCA": [("AMX-30 DCA", [["amx30"], ["dca", "spaag", "antiaircraft"]])],
 "CV 90105": [("CV90105 tank", [["cv90"], ["105"]])],
 "ItPsV 90": [("ItPsV 90 Marksman", [["itpsv"]])],
 "SIDAM 25": [("SIDAM 25", [["sidam"]])],
 "Pvrbv 551": [("Pvrbv 551", [["pvrbv"]])],
 "VEAK 40": [("VEAK 40", [["veak"]])],
 "Object 248": [("Object 248 tank", [["object248"]])],
 # ---- aircraft ----
 "P-47M-1-RE": [("P-47M Thunderbolt", [["p47m"]])],
 "Su-2 MV-5": [("Sukhoi Su-2 aircraft", [["su2"], ["sukhoi", "aircraft", "bomber"]])],
 "Tandem MAI": [("Tandem MAI aircraft", [["tandemmai"]])],
 "LaGG-3-8": [("LaGG-3 aircraft", [["lagg3"]])],
 "Ki-10-II": [("Kawasaki Ki-10 aircraft", [["ki10"]])],
 "Ki-21-Ia": [("Mitsubishi Ki-21 bomber", [["ki21"]])],
 "B6N1 Model 11": [("Nakajima B6N Tenzan", [["b6n"]])],
 "B6N2 Model 12": [("Nakajima B6N Tenzan", [["b6n"]])],
 "Ki-44-I 34": [("Nakajima Ki-44 Shoki", [["ki44"]])],
 "Ki-44-I": [("Nakajima Ki-44 Shoki", [["ki44"]])],
 "Ki-49-IIb": [("Nakajima Ki-49 Donryu", [["ki49"]])],
 "P1Y1 mod. 11": [("Yokosuka P1Y Ginga", [["p1y"]])],
 "A6M3 mod. 22": [("Mitsubishi A6M3 Zero", [["a6m3"]]), ("Mitsubishi A6M Zero fighter", [["a6m"]])],
 "Ki-43-III otsu": [("Nakajima Ki-43 Hayabusa", [["ki43"]])],
 "G5N1": [("Nakajima G5N Shinzan", [["g5n"]])],
 "Ki-67-I Ko": [("Mitsubishi Ki-67 Hiryu", [["ki67"]])],
 "Ki-67-I otsu": [("Mitsubishi Ki-67 Hiryu", [["ki67"]])],
 "A7M1 (NK9H)": [("Mitsubishi A7M Reppu", [["a7m"]])],
 "J2M2": [("Mitsubishi J2M Raiden", [["j2m"]])],
 "J2M5": [("Mitsubishi J2M Raiden", [["j2m"]])],
 "J6K1": [("Kawanishi J6K1 Jinpuu", [["j6k1"]])],
 "Firecrest": [("Blackburn Firecrest aircraft", [["firecrest"], ["blackburn", "aircraft"]])],
 "Thunderbolt Mk.1": [("P-47 Thunderbolt RAF aircraft", [["thunderbolt"], ["p47", "aircraft", "fighter"]])],
 "Firebrand TF Mk IV": [("Blackburn Firebrand aircraft", [["firebrand"], ["blackburn", "aircraft"]])],
 # ---- naval ----
 "USS Penescola": [("USS Pensacola CA-24 cruiser", [["pensacola"], ["cruiser", "ca24", "uss"]])],
 "USS Tenessee": [("USS Tennessee BB-43 battleship", [["tennessee"], ["battleship", "bb43"]])],
 "Battleship Tennessee": [("USS Tennessee BB-43 battleship", [["tennessee"], ["battleship", "bb43"]])],
 "Battleship Nevada": [("USS Nevada BB-36 battleship", [["nevada"], ["battleship", "bb36"]])],
 "Battleship Orion": [("HMS Orion battleship 1910", [["orion"], ["battleship"]])],
 "Battleship Colossus": [("HMS Colossus battleship 1910", [["colossus"], ["battleship"]])],
 "Battleship Centurion": [("HMS Centurion battleship 1911", [["centurion"], ["battleship"]])],
 "dreadnought HMS Centurion": [("HMS Centurion battleship 1911", [["centurion"], ["battleship"]])],
 "Marlborough battleship": [("HMS Marlborough battleship", [["marlborough"], ["battleship"]])],
 "Z12 Erich Giese": [("Z12 Erich Giese destroyer", [["erichgiese", "z12"]])],
 "Type VII-class": [("Type VII U-boat submarine", [["typevii"], ["uboat", "submarine"]])],
 "U-305 Type VII-Class": [("U-305 submarine", [["u305"]])],
 "SMS Baden": [("SMS Baden battleship", [["baden"], ["sms", "battleship"]])],
 "HNLMS Walrus-class": [("Walrus class submarine HNLMS", [["walrus"], ["submarine"]])],
 "Type K-class": [("Soviet K-class submarine", [["kclass"], ["submarine"]]), ("K-21 Soviet submarine", [["k21"], ["submarine"]])],
 "L-3": [("L-3 Soviet submarine", [["l3"], ["submarine"]])],
 "L-4": [("L-4 Soviet submarine", [["l4"], ["submarine"]])],
 "Pr. 69": [("Kronshtadt battlecruiser", [["kronshtadt"]])],
 "Pr. 61M": [("Kashin class destroyer", [["kashin"]])],
 "Pr. 61M Kashin-class destroyer": [("Kashin class destroyer", [["kashin"]])],
 "Pr. 11352": [("Krivak class frigate Project 1135", [["krivak", "1135"]])],
 "Pr. 11352 missile patrol ship": [("Krivak class frigate Project 1135", [["krivak", "1135"]])],
 "Pr. 1155": [("Udaloy class destroyer", [["udaloy", "udaloi"]])],
 "Pr. 956": [("Sovremennyy class destroyer", [["sovremenn"]])],
 "Soviet missile destroyer Pr.956": [("Sovremennyy class destroyer", [["sovremenn"]])],
 "Pr. 11540": [("Neustrashimy class frigate", [["neustrashimy"]])],
 "Pr. 11540 missile frigate": [("Neustrashimy class frigate", [["neustrashimy"]])],
 "Pr. 11661K": [("Gepard class frigate Project 11661", [["gepard"], ["frigate", "11661"]])],
 "Pr. 11661K missile frigate": [("Gepard class frigate Project 11661", [["gepard"], ["frigate", "11661"]])],
 "Pr. 1144": [("Pyotr Velikiy cruiser", [["kirov", "pyotrvelikiy"]]), ("Kirov cruiser 099", [["kirov", "pyotrvelikiy"]])],
 "Pr. 1144 nuclear-powered cruiser": [("Pyotr Velikiy cruiser", [["kirov", "pyotrvelikiy"]])],
 "Pr. 1134B": [("Kara class cruiser", [["kara"], ["cruiser"]])],
 "Pr. 885": [("Yasen class submarine Severodvinsk", [["yasen", "severodvinsk"]])],
 "Soviet missile submarine Pr.885": [("Yasen class submarine Severodvinsk", [["yasen", "severodvinsk"]])],
 "Pr. 971": [("Akula class submarine", [["akula"]])],
 "Pr. 971 nuclear-powered submarine": [("Akula class submarine", [["akula"]])],
 "IJN Ayanami": [("Japanese destroyer Ayanami", [["ayanami"], ["destroyer", "japanese", "ijn"]])],
 "IJN Sendai": [("Japanese cruiser Sendai", [["sendai"], ["cruiser", "japanese", "ijn"]])],
 "light cruiser IJN Sendai": [("Japanese cruiser Sendai", [["sendai"], ["cruiser"]])],
 "Light cruiser Sendai": [("Japanese cruiser Sendai", [["sendai"], ["cruiser"]])],
 "IJN Tone": [("Japanese cruiser Tone", [["tone"], ["cruiser", "japanese", "ijn"]])],
 "IJN Hyuga": [("Japanese battleship Hyuga", [["hyuga"], ["battleship", "japanese", "ijn"]])],
 "IJN Settsu": [("Japanese battleship Settsu", [["settsu"], ["battleship", "japanese"]])],
 "IJN Ise": [("Japanese battleship Ise", [["ise"], ["battleship", "japanese", "ijn"]])],
 "IJN Kako": [("Japanese cruiser Kako", [["kako"], ["cruiser", "japanese", "ijn"]])],
 "armored cruiser IJN Ikoma": [("Japanese cruiser Ikoma", [["ikoma"], ["cruiser", "japanese"]])],
 "heavy cruiser IJN Mogami": [("Japanese cruiser Mogami 1935", [["mogami"], ["cruiser"]])],
 "Mogami Heavy Cruiser": [("Japanese cruiser Mogami 1935", [["mogami"], ["cruiser"]])],
 "JDS Takatsuk": [("JDS Takatsuki destroyer", [["takatsuki"]])],
 "JDS Takatsuki": [("JDS Takatsuki destroyer", [["takatsuki"]])],
 "JDS Asagiri": [("JDS Asagiri destroyer", [["asagiri"]])],
 "JDS Asashio": [("JDS Asashio submarine", [["asashio"]])],
 "HMS Type 12": [("Whitby class frigate HMS Whitby", [["whitby", "type12"]])],
 "HMS Type 12I missile frigate": [("Leander class frigate HMS Leander", [["leander"]])],
 "HMS Type 21": [("Amazon class frigate HMS Amazon", [["amazon", "type21"], ["frigate", "hms"]])],
 "HMS Type 21 missile frigate": [("Amazon class frigate HMS Amazon", [["amazon", "type21"], ["frigate", "hms"]])],
 "HMS Type 22": [("Broadsword class frigate HMS Broadsword", [["broadsword", "type22"]])],
 "HMS Type 22 missile frigate": [("Broadsword class frigate HMS Broadsword", [["broadsword", "type22"]])],
 "HMS Type 31": [("Type 31 frigate Royal Navy", [["type31"], ["frigate"]])],
 "Niedersachsen missile frigate": [("F208 Niedersachsen frigate", [["niedersachsen"]])],
 "USS Bunker Hill missile cruiser": [("USS Bunker Hill CG-52 cruiser", [["bunkerhill"], ["cruiser", "cg52"]])],
 "USS Long Beach nuclear-powered missile cruiser": [("USS Long Beach CGN-9 cruiser", [["longbeach"], ["cruiser", "cgn9", "cgn"]])],
 "USS South Carolina missile cruiser": [("USS South Carolina CGN-37 cruiser", [["southcarolina"], ["cruiser", "cgn"]])],
 "HNLMS Karel Doorman missile frigate": [("HNLMS Karel Doorman frigate F827", [["kareldoorman"]])],
 "USS Knox missile frigate": [("USS Knox FF-1052 frigate", [["knox"], ["frigate", "ff1052"]])],
 "German missile frigate Baden-Württemberg": [("Baden-Wurttemberg frigate F222", [["badenwurttemberg", "badenwurtemberg"], ["f222", "frigate"]])],
 "German missile frigate Sachsen": [("Sachsen frigate F219", [["sachsen"], ["frigate", "f219"]])],
 "British missile submarine HMS Swiftsure": [("HMS Swiftsure submarine S126", [["swiftsure"], ["submarine", "s126"]])],
 "American missile cruiser USS Albany": [("USS Albany CG-10 cruiser", [["albany"], ["cruiser", "cg10"]])],
 "light cruiser “Maxim Gorky”": [("Soviet cruiser Maxim Gorky", [["maximgorky"], ["cruiser"]])],
 "SS-563 Tang": [("USS Tang SS-563 submarine", [["tang"], ["ss563", "submarine"]])],
 "Sovetskij Soyuz": [("Sovetsky Soyuz battleship", [["sovetskysoyuz", "sovetskijsoyuz", "sovetskii"]])],
 "“Novorossiysk”": [("Soviet battleship Novorossiysk", [["novorossiysk"]])],
 "USS Belknap Missile cruiser": [("USS Belknap CG-26 cruiser", [["belknap"]])],
 "light cruiser HMS Dido": [("HMS Dido cruiser", [["dido"], ["cruiser", "hms"]])],
 "Light cruiser Dido": [("HMS Dido cruiser", [["dido"], ["cruiser", "hms"]])],
 "light cruiser USS Helena": [("USS Helena CL-50 cruiser", [["helena"], ["cruiser", "cl50"]])],
}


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
    wrong = veh._COMMONS_WRONG_BRANCH.get(branch, ())
    queries = list(C[name])
    # auto intitle query from first group's first alternative
    tok = C[name][0][1][0][0]
    if tok.isalnum() and len(tok) >= 3:
        queries.append((f"intitle:{tok}", C[name][0][1]))
    for query, groups in queries:
        pages = await commons_search2(query)
        for p in pages:
            title = p.get("title") or ""
            tl = title.lower()
            if any(k in tl for k in veh._COMMONS_SKIP):
                continue
            if any(k in tl for k in v2._EXTRA_SKIP):
                continue
            if any(k in tl for k in SKIP_WORDS):
                continue
            if any(w in tl for w in wrong):
                continue
            cats = " ".join(c.get("title", "") for c in (p.get("categories") or []))
            tu = v2.unorm(title)
            cu = v2.unorm(title + " " + cats)
            if not all(any(v2.unorm(a) in cu for a in g) for g in groups):
                continue
            if branch == "naval" and not any(s in cu for s in SHIP_WORDS):
                continue
            if name.startswith("Puma") and not any(s in cu for s in TANK_WORDS):
                continue
            thumb = (p.get("thumbnail") or {}).get("source")
            if thumb:
                return thumb.split("?")[0], title, query
        await asyncio.sleep(0.4)
    return None


async def main():
    vehicles = veh.get_vehicles()
    missing = [v for v in vehicles if not v.get("photo_url")]
    results, misses = {}, []
    for v in missing:
        name = v["name"]
        if name not in C:
            misses.append(name + " (no curated entry)")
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
