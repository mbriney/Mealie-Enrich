#!/usr/bin/env python3
"""
Mealie Ingredient Parser - Final working version
Root cause was unit objects with id=null causing 500.
Fix: get_or_create units same as foods, or skip unit if can't resolve.
Resume-safe. Run with: python3 mealie_parse_ingredients.py
"""

import json, os, subprocess, time, os
from urllib.parse import quote_plus

MEALIE_URL = os.environ.get("MEALIE_URL", "https://your-mealie-instance.com")
TOKEN = os.environ.get("MEALIE_TOKEN", "YOUR_MEALIE_API_TOKEN")
HEADERS = ["-H", f"Authorization: Bearer {TOKEN}", "-H", "Content-Type: application/json"]
PROGRESS_FILE = "mealie_parse_progress.json"

def api_get(path):
    r = subprocess.run(["curl", "-s"] + HEADERS + [MEALIE_URL + path],
                       capture_output=True, text=True, timeout=15)
    if not r.stdout.strip(): return {}
    try: return json.loads(r.stdout)
    except: return {}

def api_post(path, payload):
    r = subprocess.run(["curl", "-s", "-X", "POST"] + HEADERS +
                       ["--data", json.dumps(payload), MEALIE_URL + path],
                       capture_output=True, text=True, timeout=30)
    if not r.stdout.strip(): return None
    try: return json.loads(r.stdout)
    except: return None

def api_patch(path, payload):
    r = subprocess.run(["curl", "-s", "-X", "PATCH"] + HEADERS +
                       ["--data", json.dumps(payload), MEALIE_URL + path],
                       capture_output=True, text=True, timeout=30)
    if not r.stdout.strip(): return {"error": "empty"}
    try: return json.loads(r.stdout)
    except: return {"error": r.stdout}

def fetch_all_slugs():
    page, slugs = 1, []
    while True:
        data = api_get(f"/api/recipes?page={page}&perPage=100")
        items = data.get("items", [])
        slugs.extend([(i["slug"], i["name"]) for i in items])
        if len(items) < 100 or not data.get("next"): break
        page += 1
    return slugs

def load_cache(endpoint):
    """Load all items from a paginated endpoint into name->full object dict."""
    cache = {}
    page = 1
    while True:
        data = api_get(f"{endpoint}?page={page}&perPage=100")
        items = data.get("items", [])
        for item in items:
            cache[item["name"].lower().strip()] = item
        if len(items) < 100 or not data.get("next"): break
        page += 1
    return cache

def get_or_create(name, cache, endpoint):
    """Return full object for name — search, then create if needed."""
    key = name.lower().strip()
    if key in cache:
        return cache[key]

    search = api_get(f"{endpoint}?search={quote_plus(key)}&perPage=20")
    for item in search.get("items", []):
        if item["name"].lower().strip() == key:
            cache[key] = item
            return item

    result = api_post(endpoint, {"name": name.strip()})
    if result and "id" in result:
        cache[key] = result
        return result

    # Race condition fallback
    search2 = api_get(f"{endpoint}?search={quote_plus(key)}&perPage=20")
    for item in search2.get("items", []):
        if item["name"].lower().strip() == key:
            cache[key] = item
            return item

    return None

def load_progress():
    if os.path.exists(PROGRESS_FILE):
        with open(PROGRESS_FILE) as f: return json.load(f)
    return {"completed_slugs": [], "stats": {"parsed": 0, "skipped": 0, "failed": 0}}

def save_progress(progress):
    with open(PROGRESS_FILE, "w") as f: json.dump(progress, f, indent=2)

def main():
    print("=== Mealie Ingredient Parser ===\n")
    progress = load_progress()
    completed = set(progress["completed_slugs"])
    stats = progress["stats"]
    print(f"Previously completed: {len(completed)} recipes")

    print("Loading existing Foods and Units...")
    food_cache = load_cache("/api/foods")
    unit_cache = load_cache("/api/units")
    print(f"  {len(food_cache)} foods, {len(unit_cache)} units in database")

    slugs = fetch_all_slugs()
    remaining = [(s, n) for s, n in slugs if s not in completed]
    print(f"Remaining: {len(remaining)} of {len(slugs)} recipes\n")

    for i, (slug, name) in enumerate(remaining):
        print(f"[{i+1}/{len(remaining)}] {name}")

        recipe = api_get(f"/api/recipes/{slug}")
        if not recipe or "recipeIngredient" not in recipe:
            print(f"  SKIP: could not fetch")
            completed.add(slug); progress["completed_slugs"] = list(completed)
            save_progress(progress); continue

        ingredients = recipe.get("recipeIngredient") or []
        if not ingredients:
            print(f"  SKIP: no ingredients")
            completed.add(slug); progress["completed_slugs"] = list(completed)
            save_progress(progress); continue

        to_parse_idx = [j for j, ing in enumerate(ingredients) if not ing.get("food")]

        if not to_parse_idx:
            print(f"  SKIP: all {len(ingredients)} already linked")
            stats["skipped"] += len(ingredients)
            completed.add(slug); progress["completed_slugs"] = list(completed)
            progress["stats"] = stats; save_progress(progress); continue

        print(f"  Parsing {len(to_parse_idx)} of {len(ingredients)} ingredients...")

        # Bulk parse all unlinked texts
        texts = [(ingredients[j].get("note") or ingredients[j].get("display") or "").strip()
                 for j in to_parse_idx]
        texts = [t if t else "ingredient" for t in texts]

        parsed_results = api_post("/api/parser/ingredients", {"ingredients": texts})
        if not isinstance(parsed_results, list) or len(parsed_results) != len(to_parse_idx):
            parsed_results = []
            for text in texts:
                r = api_post("/api/parser/ingredient", {"ingredient": text})
                parsed_results.append(r)
                time.sleep(0.05)

        # Build updated ingredient list
        updated_ingredients = list(ingredients)

        for k, j in enumerate(to_parse_idx):
            original = ingredients[j]
            parsed = parsed_results[k] if k < len(parsed_results) else None
            parsed_ing = (parsed or {}).get("ingredient", {}) if isinstance(parsed, dict) else {}

            updated = dict(original)

            # Resolve food
            food_name = (parsed_ing.get("food") or {}).get("name", "").strip()
            if food_name:
                food_obj = get_or_create(food_name, food_cache, "/api/foods")
                if food_obj:
                    updated["food"] = food_obj
                    stats["parsed"] += 1
                else:
                    stats["failed"] += 1
            else:
                stats["failed"] += 1

            # Resolve unit — MUST have real ID or leave null
            unit_name = (parsed_ing.get("unit") or {}).get("name", "").strip()
            if unit_name:
                unit_obj = get_or_create(unit_name, unit_cache, "/api/units")
                if unit_obj and unit_obj.get("id"):
                    updated["unit"] = unit_obj
                # If can't resolve, leave unit as original (null)

            # Update quantity if parser found one
            if parsed_ing.get("quantity") and parsed_ing["quantity"] != 0.0:
                updated["quantity"] = parsed_ing["quantity"]

            # Update note (prep text)
            if parsed_ing.get("note") is not None:
                updated["note"] = parsed_ing["note"]

            # Always preserve original referenceId
            updated["referenceId"] = original["referenceId"]

            updated_ingredients[j] = updated

        # Patch the whole recipe at once (now safe — no unit with id=null)
        patch_result = api_patch(f"/api/recipes/{slug}", {
            "recipeIngredient": updated_ingredients
        })

        if "id" in patch_result or "slug" in patch_result:
            linked = sum(1 for i in updated_ingredients if i.get("food"))
            print(f"  ok {linked}/{len(updated_ingredients)} linked to Foods")
        else:
            print(f"  WARN patch failed: {str(patch_result)[:200]}")

        completed.add(slug)
        progress["completed_slugs"] = list(completed)
        progress["stats"] = stats
        save_progress(progress)
        time.sleep(0.3)

    print(f"\n=== Complete ===")
    print(f"  Recipes processed:  {len(completed)}")
    print(f"  Ingredients linked: {stats['parsed']}")
    print(f"  Already done:       {stats['skipped']}")
    print(f"  Failures:           {stats['failed']}")
    print(f"  Foods in database:  {len(food_cache)}")
    print(f"  Units in database:  {len(unit_cache)}")
    print(f"\nSafe to re-run — completed recipes will be skipped.")

if __name__ == "__main__":
    main()
