#!/usr/bin/env python3
"""
Fetch full recipe details (instructions + ingredients) for tool detection.
Saves mealie_full.json for analysis.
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

def extract_text(recipe):
    """Pull all text from instructions and ingredient notes into one blob."""
    parts = []
    for step in (recipe.get("recipeInstructions") or []):
        parts.append(step.get("text", ""))
    for ing in (recipe.get("recipeIngredient") or []):
        parts.append(ing.get("note", "") or ing.get("display", "") or "")
    return " ".join(parts).lower()

def main():
    print("=== Fetching full recipe details for tool detection ===\n")
    slugs = fetch_all_slugs()
    total = len(slugs)
    print(f"Found {total} recipes. Fetching details...\n")

    results = []
    for i, (slug, name) in enumerate(slugs):
        print(f"[{i+1}/{total}] {name}")
        detail = fetch_detail(slug)
        if not detail:
            continue
        results.append({
            "slug": slug,
            "name": name,
            "text": extract_text(detail),
        })
        time.sleep(0.05)

    with open("mealie_full.json", "w") as f:
        json.dump(results, f)

    print(f"\nDone. Saved {len(results)} recipes to mealie_full.json")
    print("Upload mealie_full.json to Claude for tool analysis.")

if __name__ == "__main__":
    main()
