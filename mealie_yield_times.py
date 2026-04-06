#!/usr/bin/env python3
"""
Mealie Yield, Servings & Time Fixer
- Estimates servings and yield for recipes missing them
- Estimates prep/cook times for recipes missing all times
- Normalizes existing yield strings to "N servings" format
- Normalizes time string casing inconsistencies

Usage: python3 mealie_yield_times.py
Resume-safe — progress saved to mealie_yield_times_progress.json after each recipe.
"""

import json, subprocess, time, os, re

MEALIE_URL = os.environ.get("MEALIE_URL", "https://your-mealie-instance.com")
TOKEN      = os.environ.get("MEALIE_TOKEN", "YOUR_MEALIE_API_TOKEN")
HEADERS    = ["-H", f"Authorization: Bearer {TOKEN}", "-H", "Content-Type: application/json"]
PROGRESS_FILE = "mealie_yield_times_progress.json"

def api_get(path):
    r = subprocess.run(["curl", "-s"] + HEADERS + [MEALIE_URL + path],
                       capture_output=True, text=True, timeout=15)
    if not r.stdout.strip(): return {}
    try: return json.loads(r.stdout)
    except: return {}

def api_patch(path, payload):
    r = subprocess.run(["curl", "-s", "-X", "PATCH"] + HEADERS +
                       ["--data", json.dumps(payload), MEALIE_URL + path],
                       capture_output=True, text=True, timeout=15)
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

def normalize_yield(raw_yield, servings):
    """Convert messy yield string + servings number to clean 'N servings'."""
    if servings:
        try:
            n = int(float(str(servings).strip()))
            return f"{n} servings"
        except:
            pass
    if raw_yield:
        nums = re.findall(r'\d+', str(raw_yield))
        if nums:
            return f"{nums[0]} servings"
    return str(raw_yield).strip() if raw_yield else None

def normalize_time(raw):
    """Normalize time string casing: '1 Hour 30 Minutes' -> '1 hour 30 minutes'."""
    if not raw: return None
    return raw.strip().lower()

def claude_estimate(recipe_name, categories, tags):
    """Ask Claude to estimate servings, prep, cook, and total time."""
    prompt = (
        f'For the recipe "{recipe_name}"'
        f' (categories: {", ".join(categories) or "unknown"}, tags: {", ".join(tags[:5]) or "unknown"}),\n'
        f'estimate realistic values for a home cook.\n\n'
        f'Respond ONLY with a JSON object with these exact keys:\n'
        f'  servings: integer\n'
        f'  prepTime: string like "15 minutes" or "1 hour" (null if no prep needed)\n'
        f'  cookTime: string like "30 minutes" or "1 hour 30 minutes" (null if no cooking)\n'
        f'  totalTime: string combining prep + cook\n\n'
        f'Example: {{"servings":4,"prepTime":"15 minutes","cookTime":"30 minutes","totalTime":"45 minutes"}}'
    )
    r = subprocess.run(
        ["curl", "-s", "-X", "POST",
         "-H", "Content-Type: application/json",
         "-H", f"x-api-key: {os.environ.get('ANTHROPIC_API_KEY', '')}",
         "-H", "anthropic-version: 2023-06-01",
         "--data", json.dumps({
             "model": "claude-sonnet-4-20250514",
             "max_tokens": 150,
             "messages": [{"role": "user", "content": prompt}]
         }),
         "https://api.anthropic.com/v1/messages"],
        capture_output=True, text=True, timeout=30
    )
    try:
        data = json.loads(r.stdout)
        text = data["content"][0]["text"].strip().replace("```json","").replace("```","").strip()
        return json.loads(text)
    except:
        return None

def load_progress():
    if os.path.exists(PROGRESS_FILE):
        with open(PROGRESS_FILE) as f: return json.load(f)
    return {"done": [], "stats": {"estimated": 0, "normalized": 0, "skipped": 0, "failed": 0}}

def save_progress(p):
    with open(PROGRESS_FILE, "w") as f: json.dump(p, f, indent=2)

def main():
    print("=== Mealie Yield, Servings & Time Fixer ===\n")
    progress = load_progress()
    done  = set(progress["done"])
    stats = progress["stats"]
    print(f"Previously completed: {len(done)} recipes")

    slugs     = fetch_all_slugs()
    remaining = [(s, n) for s, n in slugs if s not in done]
    print(f"Remaining: {len(remaining)} of {len(slugs)} recipes\n")

    for i, (slug, name) in enumerate(remaining):
        print(f"[{i+1}/{len(remaining)}] {name}")

        recipe = api_get(f"/api/recipes/{slug}")
        if not recipe:
            done.add(slug); progress["done"] = list(done); save_progress(progress); continue

        current_yield = recipe.get("recipeYield") or ""
        current_prep  = recipe.get("prepTime")    or ""
        current_cook  = recipe.get("cookTime")    or ""
        current_total = recipe.get("totalTime")   or ""
        categories    = [c["name"] for c in (recipe.get("recipeCategory") or [])]
        tags          = [t["name"] for t in (recipe.get("tags") or [])]

        needs_times    = not current_prep and not current_cook and not current_total
        needs_servings = not current_yield or not re.search(r'\d', current_yield)

        patch = {}

        # Normalize existing time casing regardless
        for field, val in [("prepTime", current_prep), ("cookTime", current_cook), ("totalTime", current_total)]:
            if val:
                normed = normalize_time(val)
                if normed != val:
                    patch[field] = normed

        if needs_times or needs_servings:
            print(f"  Estimating (times={'yes' if needs_times else 'no'}, servings={'yes' if needs_servings else 'no'})...")
            est = claude_estimate(name, categories, tags)

            if est:
                if needs_servings and est.get("servings"):
                    normed = normalize_yield(current_yield, est["servings"])
                    if normed: patch["recipeYield"] = normed

                if needs_times:
                    if est.get("prepTime"):  patch["prepTime"]  = normalize_time(est["prepTime"])
                    if est.get("cookTime"):  patch["cookTime"]  = normalize_time(est["cookTime"])
                    if est.get("totalTime"): patch["totalTime"] = normalize_time(est["totalTime"])

                stats["estimated"] += 1
            else:
                print(f"  WARN: AI returned no data")
                stats["failed"] += 1

        elif current_yield and not re.search(r'\d', current_yield):
            # Has yield string but no number — normalize what we can
            normed = normalize_yield(current_yield, None)
            if normed and normed != current_yield:
                patch["recipeYield"] = normed
                stats["normalized"] += 1

        if patch:
            result = api_patch(f"/api/recipes/{slug}", patch)
            if "id" in result or "slug" in result:
                parts = []
                if "recipeYield" in patch: parts.append(f"yield={patch['recipeYield']!r}")
                if "prepTime"    in patch: parts.append(f"prep={patch['prepTime']!r}")
                if "cookTime"    in patch: parts.append(f"cook={patch['cookTime']!r}")
                if "totalTime"   in patch: parts.append(f"total={patch['totalTime']!r}")
                print(f"  ok — {', '.join(parts)}")
            else:
                print(f"  WARN patch failed: {str(result)[:100]}")
                stats["failed"] += 1
        else:
            print(f"  SKIP: already complete")
            stats["skipped"] += 1

        done.add(slug)
        progress["done"]  = list(done)
        progress["stats"] = stats
        save_progress(progress)
        time.sleep(0.4)

    print(f"\n=== Complete ===")
    print(f"  AI estimated:   {stats['estimated']}")
    print(f"  Normalized:     {stats['normalized']}")
    print(f"  Already done:   {stats['skipped']}")
    print(f"  Failed:         {stats['failed']}")
    print(f"\nSafe to re-run — completed recipes will be skipped.")

if __name__ == "__main__":
    main()
