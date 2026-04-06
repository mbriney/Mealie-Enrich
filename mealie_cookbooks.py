#!/usr/bin/env python3
"""
Mealie Cookbook Creator
Creates 4 cookbooks with dynamic tag/category filters.
Usage: python3 mealie_cookbooks.py
"""

import json, subprocess, os

MEALIE_URL = os.environ.get("MEALIE_URL", "https://your-mealie-instance.com")
TOKEN = os.environ.get("MEALIE_TOKEN", "YOUR_MEALIE_API_TOKEN")
HEADERS = ["-H", f"Authorization: Bearer {TOKEN}", "-H", "Content-Type: application/json"]

def get(path):
    r = subprocess.run(["curl", "-s"] + HEADERS + [MEALIE_URL + path], capture_output=True, text=True)
    try: return json.loads(r.stdout)
    except: return {}

def post(path, payload):
    r = subprocess.run(["curl", "-s", "-X", "POST"] + HEADERS +
                       ["--data", json.dumps(payload), MEALIE_URL + path],
                       capture_output=True, text=True)
    try: return json.loads(r.stdout)
    except: return {}

def put(path, payload):
    r = subprocess.run(["curl", "-s", "-X", "PUT"] + HEADERS +
                       ["--data", json.dumps(payload), MEALIE_URL + path],
                       capture_output=True, text=True)
    try: return json.loads(r.stdout)
    except: return {}

# Cookbooks to create
# queryFilterString uses: tags.slug IN ["slug1","slug2"] or categories.slug IN ["slug"]
# Multiple tag conditions use AND/OR logic
COOKBOOKS = [
    # Method
    {
        "name": "Instant Pot",
        "description": "All Instant Pot and pressure cooker recipes",
        "queryFilterString": 'tags.slug IN ["instant-pot", "pressure-cooker"]',
    },
    {
        "name": "Quick Recipes",
        "description": "Ready in 30 minutes or less",
        "queryFilterString": 'tags.slug IN ["quick"]',
    },
    {
        "name": "Easy Recipes",
        "description": "Simple weeknight dinners and comfort food",
        "queryFilterString": 'tags.slug IN ["weeknight", "comfort-food"]',
    },
    # Nutrition-based
    {
        "name": "Low Calorie",
        "description": "Under 400 calories per serving",
        "queryFilterString": 'nutrition.calories IS NOT NULL AND nutrition.calories < "400"',
    },
    {
        "name": "High Protein",
        "description": "25g or more protein per serving",
        "queryFilterString": 'nutrition.proteinContent IS NOT NULL AND nutrition.proteinContent >= "25"',
    },
    {
        "name": "Low Carb",
        "description": "Under 20g carbs per serving (keto-friendly)",
        "queryFilterString": 'nutrition.carbohydrateContent IS NOT NULL AND nutrition.carbohydrateContent < "20"',
    },
    # Diet
    {
        "name": "Vegetarian",
        "description": "No meat — includes eggs and dairy",
        "queryFilterString": 'tags.slug IN ["vegetarian"]',
    },
    {
        "name": "Vegan",
        "description": "Fully plant-based recipes",
        "queryFilterString": 'tags.slug IN ["vegan"]',
    },
    {
        "name": "Mediterranean",
        "description": "Fish, seafood, vegetables, olive oil, legumes",
        "queryFilterString": 'tags.slug IN ["salmon", "seafood", "greek", "middle-eastern", "vegetarian"]',
    },
    {
        "name": "Healthy Recipes",
        "description": "Lighter, Mediterranean-friendly meals",
        "queryFilterString": 'tags.slug IN ["vegetarian", "vegan", "salad"]',
    },
]

def main():
    print("=== Mealie Cookbook Creator ===\n")

    # Check existing cookbooks
    existing = get("/api/households/cookbooks")
    existing_names = {b["name"] for b in existing.get("items", [])}
    print(f"Existing cookbooks: {existing_names or 'none'}")

    for cookbook in COOKBOOKS:
        name = cookbook["name"]

        if name in existing_names:
            print(f"  SKIP: {name!r} already exists")
            continue

        # Create the cookbook
        result = post("/api/households/cookbooks", {
            "name": name,
            "description": cookbook["description"],
            "public": False,
            "queryFilterString": "",
        })

        if "id" not in result:
            print(f"  FAIL creating {name!r}: {result}")
            continue

        book_id = result["id"]

        # Set the filter via PUT (queryFilterString needs a separate update)
        updated = put(f"/api/households/cookbooks/{book_id}", {
            "id": book_id,
            "name": name,
            "description": cookbook["description"],
            "public": False,
            "queryFilterString": cookbook["queryFilterString"],
        })

        parts = updated.get("queryFilter", {}).get("parts", [])
        qs = updated.get("queryFilterString", "")

        if parts:
            # Count matching recipes
            filter_slug = cookbook["queryFilterString"].split('"')[1]  # rough extract
            count_r = get(f"/api/recipes?tags={filter_slug}&perPage=1")
            count = count_r.get("total", "?")
            print(f"  ok {name!r} — filter: {qs!r} (~{count} recipes)")
        else:
            print(f"  WARN {name!r} — filter may not have parsed: {qs!r}")

    print("\nDone. Check your Mealie cookbooks sidebar.")

if __name__ == "__main__":
    main()
