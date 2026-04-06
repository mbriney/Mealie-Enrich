# mealie-enrich

A collection of scripts to automatically enrich your [Mealie](https://mealie.io) recipe library with tags, categories, tools, ingredients, nutrition data, and smart cookbooks.

## What it does

| Feature | Description |
|---|---|
| **Tags & Categories** | Auto-classifies recipes by cuisine, cooking method, protein, and more |
| **Tools** | Detects required equipment from instruction text (Instant Pot, Dutch Oven, Wok, Whisk, etc.) |
| **Ingredients / Foods** | Parses ingredient lines using Mealie's NLP parser and links them to the Foods database |
| **Nutrition** | Estimates calories and macros using Claude AI |
| **Cookbooks** | Creates dynamic cookbooks (Instant Pot, Quick, Healthy, Low Calorie, etc.) that auto-update |

## Requirements

- Python 3.8+
- A running [Mealie](https://mealie.io) instance
- A Mealie API token (Settings → API Tokens)
- An [Anthropic API key](https://console.anthropic.com) (for nutrition estimation only)

## Setup

1. Clone this repo:
   ```bash
   git clone https://github.com/yourusername/mealie-enrich
   cd mealie-enrich
   ```

2. Set your credentials as environment variables:
   ```bash
   export MEALIE_URL="https://your-mealie-instance.com"
   export MEALIE_TOKEN="your-api-token-here"
   export ANTHROPIC_API_KEY="your-anthropic-key-here"  # only needed for nutrition
   ```

   Or edit `mealie_enrich.py` directly and set `MEALIE_URL` and `TOKEN` at the top.

## Usage

### Run everything (recommended)

```bash
python3 mealie_enrich.py
```

This runs all steps in order and skips anything already enriched. Safe to re-run anytime — progress is saved to `mealie_enrich_progress.json`.

### Run a single step

```bash
python3 mealie_enrich.py --step tags
python3 mealie_enrich.py --step tools
python3 mealie_enrich.py --step ingredients
python3 mealie_enrich.py --step nutrition
python3 mealie_enrich.py --step cookbooks
```

### Individual scripts (for initial bulk enrichment)

| Script | Description |
|---|---|
| `mealie_audit.py` | Generates a JSON report of gaps in your library |
| `mealie_tag_push.py` | Pushes pre-built tag/category assignments (654 recipes) |
| `mealie_tools_push.py` | Pushes pre-built tool assignments (617 recipes) |
| `mealie_parse_ingredients.py` | Parses and links all ingredient lines to Foods |
| `mealie_nutrition.py` | Fills missing nutrition data via AI estimation |
| `mealie_cookbooks.py` | Creates/updates dynamic cookbooks |
| `mealie_fetch_full.py` | Fetches full recipe details including instruction text |
| `mealie_fetch_ingredients.py` | Fetches ingredient data for analysis |

## Cookbooks

The following cookbooks are created automatically with dynamic filters:

| Cookbook | Filter |
|---|---|
| Instant Pot | Recipes tagged `instant-pot` or `pressure-cooker` |
| Quick Recipes | Recipes tagged `quick` |
| Easy Recipes | Recipes tagged `weeknight` or `comfort-food` |
| Healthy Recipes | Recipes tagged `vegetarian`, `vegan`, or `salad` |
| Low Calorie | Recipes with nutrition data and under 400 calories per serving |

Cookbooks update automatically as you add new recipes and run the enricher.

## Tag taxonomy

### Cuisine
Korean · Japanese · Indian · Thai · Italian · Mexican · American · Middle Eastern · Vietnamese · Chinese · Filipino · Greek · Moroccan · Caribbean · Pakistani · Indonesian · Persian · Spanish · Irish · German · French · African

### Method
Instant Pot · Slow Cooker · Sheet Pan · One Pot · Grilled · Air Fryer · Pressure Cooker · Stir Fry · No Cook

### Protein
Chicken · Beef · Pork · Salmon · Shrimp · Lamb · Seafood · Turkey · Eggs · Vegetarian · Vegan · Tofu

### Other
Quick · Weeknight · Spicy · Meal Prep · Holiday · Pasta · Noodles · Rice · Tacos · Sandwich · Meatballs · Curry · BBQ · Comfort Food

## Notes

- **Nutrition estimates** are AI-generated approximations — useful for planning, not clinical use.
- The tag/category and tool assignments embedded in `mealie_tag_push.py` and `mealie_tools_push.py` were generated for a specific library of 654 recipes. For new recipes, `mealie_enrich.py` detects tools automatically from instructions and can be extended to classify tags via the Claude API.
- Ingredient parsing uses Mealie's built-in NLP parser — quality depends on how well-formatted your ingredient lines are.

## Contributing

PRs welcome. Particularly interested in:
- Better tag classification for new recipes
- Additional cookbook templates
- Support for `requests` library instead of `curl`
- A proper CLI with `argparse`

## License

MIT
