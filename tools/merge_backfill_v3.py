#!/usr/bin/env python3
"""Merge /tmp/photo_backfill_v3.json into data/vehicles.json after review.
Verifies every photo URL answers HTTP 200 (HEAD, falling back to a ranged GET)
before applying; backs up vehicles.json to /tmp first. Prints final coverage.
"""
import json
import shutil
import sys
import urllib.request

sys.path.insert(0, "/home/hatch/workspace/war-thunder-mobile-bot")
from bot import vehicles as veh

BASE = "/home/hatch/workspace/war-thunder-mobile-bot/data/"
RESULTS = json.load(open(BASE + "photo_backfill_v3_2026-12-11.json"))
DROP = set(json.load(open(BASE + "photo_backfill_v3_drop.json")))
RESULTS = {k: v for k, v in RESULTS.items() if v["name"] not in DROP and k not in DROP}
# v3b targeted re-seek overrides v3 picks; its own review drops removed
V3B_DROP = {"Pr. 885", "Soviet missile submarine Pr.885", "RakJPz II (HOT)", "RakJPz 2 (HOT)"}
v3b = {k: v for k, v in json.load(open(BASE + "photo_backfill_v3b_2026-12-11.json")).items()
       if v["name"] not in V3B_DROP}
RESULTS.update(v3b)
# v3c/v3d category-verified picks override earlier ones
RESULTS.update(json.load(open(BASE + "photo_backfill_v3c_2026-12-11.json")))
RESULTS.update(json.load(open(BASE + "photo_backfill_v3d_2026-12-11.json")))


def ok_url(url: str) -> bool:
    for method, headers in (("HEAD", {}), ("GET", {"Range": "bytes=0-1023"})):
        try:
            req = urllib.request.Request(url, method=method,
                                         headers={"User-Agent": "Mozilla/5.0", **headers})
            with urllib.request.urlopen(req, timeout=25) as r:
                if r.status in (200, 206):
                    return True
        except Exception:
            continue
    return False


def main():
    vehicles = veh.get_vehicles()
    by_id = {v["id"]: v for v in vehicles}
    shutil.copy("/home/hatch/workspace/war-thunder-mobile-bot/data/vehicles.json",
                "/home/hatch/workspace/war-thunder-mobile-bot/data/vehicles_pre_v3_backup.json")
    applied, bad = 0, []
    for vid, r in RESULTS.items():
        v = by_id.get(vid)
        if not v or v.get("photo_url"):
            continue
        if not ok_url(r["photo_url"]):
            bad.append((r["name"], "URL check failed"))
            continue
        v["photo_url"] = r["photo_url"]
        v["photo_source"] = "commons"
        v["enriched"] = True
        applied += 1
    veh.save_vehicles()
    total = len(vehicles)
    with_photo = sum(1 for v in vehicles if v.get("photo_url"))
    print(f"applied={applied} coverage={with_photo}/{total} missing={total-with_photo}")
    for name, why in bad:
        print("  skipped:", name, why)


main()
