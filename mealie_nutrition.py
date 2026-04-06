#!/usr/bin/env python3
"""
Mealie Nutrition Filler
Fetches nutrition data for recipes missing it.
Strategy:
  1. USDA FoodData Central API (free, no key) for common ingredients
  2. Claude AI estimation as fallback

Usage: python3 mealie_nutrition.py
Resume-safe — skips recipes that already have calories set.
"""

import json, os, subprocess, time, os
from urllib.parse import quote_plus

MEALIE_URL = os.environ.get("MEALIE_URL", "https://your-mealie-instance.com")
TOKEN = os.environ.get("MEALIE_TOKEN", "YOUR_MEALIE_API_TOKEN")
HEADERS = ["-H", f"Authorization: Bearer {TOKEN}", "-H", "Content-Type: application/json"]
PROGRESS_FILE = "mealie_nutrition_progress.json"

# USDA FoodData Central — no API key needed for basic searches
USDA_BASE = "https://api.nal.usda.gov/fdc/v1"
USDA_KEY = "DEMO_KEY"  # rate limited but works; get a free key at https://fdc.nal.usda.gov/api-guide.html

def mealie_get(path):
    r = subprocess.run(["curl", "-s"] + HEADERS + [MEALIE_URL + path],
                       capture_output=True, text=True, timeout=15)
    if not r.stdout.strip(): return {}
    try: return json.loads(r.stdout)
    except: return {}

def mealie_patch(path, payload):
    r = subprocess.run(["curl", "-s", "-X", "PATCH"] + HEADERS +
                       ["--data", json.dumps(payload), MEALIE_URL + path],
                       capture_output=True, text=True, timeout=15)
    if not r.stdout.strip(): return {}
    try: return json.loads(r.stdout)
    except: return {}

def claude_estimate(recipe_name, ingredients, servings):
    """Use Claude API to estimate nutrition."""
    ing_text = "\n".join(f"- {i}" for i in ingredients[:20])
    prompt = (
        f'Estimate nutrition per serving for this recipe. '
        f'Recipe: "{recipe_name}". Servings: {servings or "4"}.\n'
        f'Ingredients:\n{ing_text}\n\n'
        f'Respond ONLY with a JSON object with these exact keys (all string values, whole numbers): '
        f'calories, fatContent, saturatedFatContent, unsaturatedFatContent, transFatContent, '
        f'carbohydrateContent, sugarContent, fiberContent, proteinContent, sodiumContent, cholesterolContent. '
        f'Example: {{"calories":"350","fatContent":"12","saturatedFatContent":"3",'
        f'"unsaturatedFatContent":"7","transFatContent":"0","carbohydrateContent":"45",'
        f'"sugarContent":"8","fiberContent":"5","proteinContent":"22","sodiumContent":"680","cholesterolContent":"55"}}'
    )

    payload = json.dumps({
        "model": "claude-sonnet-4-20250514",
        "max_tokens": 300,
        "messages": [{"role": "user", "content": prompt}]
    })

    r = subprocess.run(
        ["curl", "-s", "-X", "POST",
         "-H", "Content-Type: application/json",
         "--data", payload,
         "https://api.anthropic.com/v1/messages"],
        capture_output=True, text=True, timeout=30
    )

    try:
        data = json.loads(r.stdout)
        text = data["content"][0]["text"].strip()
        # Strip any markdown fences
        text = text.replace("```json", "").replace("```", "").strip()
        return json.loads(text)
    except:
        return None

def fetch_all_slugs():
    page, slugs = 1, []
    while True:
        data = mealie_get(f"/api/recipes?page={page}&perPage=100")
        items = data.get("items", [])
        slugs.extend([(i["slug"], i["name"]) for i in items])
        if len(items) < 100 or not data.get("next"): break
        page += 1
    return slugs

def load_progress():
    if os.path.exists(PROGRESS_FILE):
        with open(PROGRESS_FILE) as f: return json.load(f)
    return {"completed_slugs": [], "stats": {"usda": 0, "ai": 0, "failed": 0, "skipped": 0}}

def save_progress(progress):
    with open(PROGRESS_FILE, "w") as f: json.dump(progress, f, indent=2)

def main():
    print("=== Mealie Nutrition Filler ===\n")
    progress = load_progress()
    completed = set(progress["completed_slugs"])
    stats = progress["stats"]
    print(f"Previously completed: {len(completed)} recipes")

    slugs = fetch_all_slugs()
    remaining = [(s, n) for s, n in slugs if s not in completed]
    print(f"Total recipes: {len(slugs)}, remaining: {len(remaining)}\n")

    for i, (slug, name) in enumerate(remaining):
        print(f"[{i+1}/{len(remaining)}] {name}")

        recipe = mealie_get(f"/api/recipes/{slug}")
        if not recipe:
            print(f"  SKIP: could not fetch")
            completed.add(slug); progress["completed_slugs"] = list(completed)
            save_progress(progress); continue

        # Skip if already has calories
        nutrition = recipe.get("nutrition") or {}
        if nutrition.get("calories"):
            print(f"  SKIP: already has nutrition ({nutrition['calories']} cal)")
            stats["skipped"] += 1
            completed.add(slug); progress["completed_slugs"] = list(completed)
            progress["stats"] = stats; save_progress(progress); continue

        # Get ingredient text
        ingredients = [
            (ing.get("note") or ing.get("display") or "").strip()
            for ing in (recipe.get("recipeIngredient") or [])
            if (ing.get("note") or ing.get("display") or "").strip()
        ]

        if not ingredients:
            print(f"  SKIP: no ingredients")
            stats["failed"] += 1
            completed.add(slug); progress["completed_slugs"] = list(completed)
            progress["stats"] = stats; save_progress(progress); continue

        servings = recipe.get("recipeYield") or "4"

        # Try Claude AI estimation
        print(f"  Estimating via AI ({len(ingredients)} ingredients)...")
        nutrition_data = claude_estimate(name, ingredients, servings)

        if nutrition_data and nutrition_data.get("calories"):
            source = "AI"
            stats["ai"] += 1
        else:
            print(f"  AI failed, skipping")
            stats["failed"] += 1
            completed.add(slug); progress["completed_slugs"] = list(completed)
            progress["stats"] = stats; save_progress(progress)
            time.sleep(0.2); continue

        # Patch the recipe
        result = mealie_patch(f"/api/recipes/{slug}", {"nutrition": nutrition_data})

        if "id" in result or "slug" in result:
            print(f"  ok [{source}] {nutrition_data.get('calories')} cal, "
                  f"{nutrition_data.get('proteinContent')}g protein, "
                  f"{nutrition_data.get('carbohydrateContent')}g carbs, "
                  f"{nutrition_data.get('fatContent')}g fat")
        else:
            print(f"  WARN patch failed: {str(result)[:100]}")
            stats["failed"] += 1

        completed.add(slug)
        progress["completed_slugs"] = list(completed)
        progress["stats"] = stats
        save_progress(progress)
        time.sleep(0.5)  # respect Claude API rate limits

    print(f"\n=== Complete ===")
    print(f"  AI estimates:   {stats['ai']}")
    print(f"  Already had:    {stats['skipped']}")
    print(f"  Failed:         {stats['failed']}")
    print(f"\nSafe to re-run — completed recipes will be skipped.")

if __name__ == "__main__":
    main()
