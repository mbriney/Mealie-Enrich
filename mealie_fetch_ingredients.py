#!/usr/bin/env python3
"""
Mealie Ingredient Fetcher
Pulls all ingredient data from every recipe for Foods analysis.
Usage: python3 mealie_fetch_ingredients.py
"""

import json, os, os
import subprocess
import time

MEALIE_URL = os.environ.get("MEALIE_URL", "https://your-mealie-instance.com")
TOKEN = os.environ.get("MEALIE_TOKEN", "YOUR_MEALIE_API_TOKEN")

def get(path):
    r = subprocess.run(
        ["curl", "-s", "-H", f"Authorization: Bearer {TOKEN}", MEALIE_URL + path],
        capture_output=True, text=True, timeout=15
    )
    return json.loads(r.stdout)

def fetch_all_slugs():
    page, slugs = 1, []
    while True:
        data = get(f"/api/recipes?page={page}&perPage=100")
        items = data.get("items", [])
        slugs.extend([(i["slug"], i["name"]) for i in items])
        if len(items) < 100 or not data.get("next"):
            break
        page += 1
    return slugs

def fetch_detail(slug):
    try:
        return get(f"/api/recipes/{slug}")
    except Exception as e:
        print(f"  Error: {slug}: {e}")
        return None

def main():
    print("=== Fetching ingredient data ===\n")
    slugs = fetch_all_slugs()
    total = len(slugs)
    print(f"Found {total} recipes. Fetching ingredients...\n")

    results = []
    for i, (slug, name) in enumerate(slugs):
        print(f"[{i+1}/{total}] {name}")
        detail = fetch_detail(slug)
        if not detail:
            continue

        ingredients = []
        for ing in (detail.get("recipeIngredient") or []):
            ingredients.append({
                "note": ing.get("note", ""),
                "display": ing.get("display", ""),
                "food": ing.get("food"),
                "unit": ing.get("unit"),
                "quantity": ing.get("quantity"),
            })

        results.append({
            "slug": slug,
            "name": name,
            "ingredients": ingredients,
        })
        time.sleep(0.05)

    with open("mealie_ingredients.json", "w") as f:
        json.dump(results, f, indent=2)

    total_ings = sum(len(r["ingredients"]) for r in results)
    already_linked = sum(1 for r in results for ing in r["ingredients"] if ing.get("food"))
    print(f"\nDone.")
    print(f"  Recipes: {len(results)}")
    print(f"  Total ingredient lines: {total_ings}")
    print(f"  Already linked to Foods: {already_linked}")
    print(f"  Unlinked: {total_ings - already_linked}")
    print("\nUpload mealie_ingredients.json to Claude for analysis.")

if __name__ == "__main__":
    main()
