#!/usr/bin/env python3
"""
Mealie Recipe Audit
Fetches your full recipe library and produces a JSON report.
Usage: python3 mealie_audit.py
"""

import json, os, os
import time
import subprocess

MEALIE_URL = os.environ.get("MEALIE_URL", "https://your-mealie-instance.com")
TOKEN = os.environ.get("MEALIE_TOKEN", "YOUR_MEALIE_API_TOKEN")

def get(path):
    url = MEALIE_URL + path
    result = subprocess.run(
        ["curl", "-s", "-H", f"Authorization: Bearer {TOKEN}", url],
        capture_output=True, text=True, timeout=15
    )
    if result.returncode != 0:
        raise Exception(f"curl failed: {result.stderr}")
    return json.loads(result.stdout)

def fetch_all_recipes():
    page, all_recipes = 1, []
    while True:
        data = get(f"/api/recipes?page={page}&perPage=100")
        items = data.get("items", [])
        all_recipes.extend(items)
        print(f"  Fetched page {page} ({len(items)} recipes)")
        if len(items) < 100 or not data.get("next"):
            break
        page += 1
    return all_recipes

def fetch_detail(slug):
    try:
        return get(f"/api/recipes/{slug}")
    except Exception as e:
        print(f"  Warning: could not fetch {slug}: {e}")
        return None

def audit_recipe(r):
    issues = []
    if not r.get("image"):
        issues.append("no_image")
    if not (r.get("description") or "").strip():
        issues.append("no_description")
    if not r.get("prepTime") and not r.get("cookTime") and not r.get("totalTime"):
        issues.append("no_times")
    if not r.get("tags"):
        issues.append("no_tags")
    if not r.get("recipeCategory"):
        issues.append("no_category")
    if not r.get("recipeInstructions"):
        issues.append("no_instructions")
    if not r.get("recipeYield"):
        issues.append("no_yield")
    if not r.get("recipeIngredient"):
        issues.append("no_ingredients")
    if not (r.get("nutrition") or {}).get("calories"):
        issues.append("no_nutrition")
    return issues

def main():
    print("=== Mealie Recipe Audit ===\n")

    print("Fetching recipe list...")
    summaries = fetch_all_recipes()
    total = len(summaries)
    print(f"\nFound {total} recipes. Fetching details...\n")

    details = []
    for i, s in enumerate(summaries):
        print(f"  [{i+1}/{total}] {s['name']}")
        d = fetch_detail(s["slug"])
        if d:
            details.append(d)
        time.sleep(0.05)  # be gentle

    print(f"\nAnalyzing {len(details)} recipes...")

    report = {
        "total": len(details),
        "issues": {},
        "recipes": []
    }

    issue_buckets = {}
    for r in details:
        issues = audit_recipe(r)
        entry = {
            "name": r.get("name", "Unknown"),
            "slug": r.get("slug", ""),
            "url": f"{MEALIE_URL}/g/home/r/{r.get('slug','')}",
            "tags": [t["name"] for t in (r.get("tags") or [])],
            "categories": [c["name"] for c in (r.get("recipeCategory") or [])],
            "description": (r.get("description") or "").strip()[:120],
            "prepTime": r.get("prepTime"),
            "cookTime": r.get("cookTime"),
            "totalTime": r.get("totalTime"),
            "hasImage": bool(r.get("image")),
            "hasInstructions": bool(r.get("recipeInstructions")),
            "hasIngredients": bool(r.get("recipeIngredient")),
            "yield": r.get("recipeYield"),
            "issues": issues,
        }
        report["recipes"].append(entry)
        for issue in issues:
            issue_buckets.setdefault(issue, []).append(r.get("name", "Unknown"))

    report["issues"] = {k: {"count": len(v), "recipes": v} for k, v in issue_buckets.items()}

    # Summary to terminal
    print("\n=== AUDIT SUMMARY ===")
    print(f"Total recipes: {total}")
    labels = {
        "no_description": "Missing description",
        "no_tags":        "No tags",
        "no_category":    "No category",
        "no_times":       "No cook times",
        "no_image":       "No image",
        "no_instructions":"No instructions",
        "no_yield":       "No yield/servings",
        "no_ingredients": "No ingredients",
        "no_nutrition":   "No nutrition data",
    }
    for key, label in labels.items():
        count = report["issues"].get(key, {}).get("count", 0)
        if count:
            print(f"  {label}: {count}")

    # Write JSON report
    with open("mealie_report.json", "w") as f:
        json.dump(report, f, indent=2)
    print("\nFull report saved to: mealie_report.json")
    print("Paste the contents of that file back to Claude for analysis.")

if __name__ == "__main__":
    main()
