# mealie-enrich

A collection of scripts to automatically enrich your [Mealie](https://mealie.io) recipe library with tags, categories, tools, ingredients, nutrition data, yield/times, and smart cookbooks.

## What it does

| Feature | Description |
|---|---|
| **Tags & Categories** | Auto-classifies recipes by cuisine, cooking method, protein, and more |
| **Tools** | Detects required equipment from instruction text (Instant Pot, Dutch Oven, Wok, Whisk, etc.) |
| **Ingredients / Foods** | Parses ingredient lines using Mealie's NLP parser and links them to the Foods database |
| **Nutrition** | Estimates calories and macros using Claude AI |
| **Yield & Times** | Estimates servings, prep time, and cook time; normalizes inconsistent formatting |
| **Cookbooks** | Creates dynamic cookbooks that auto-update as you add recipes |

## Requirements

- Python 3.8+
- A running [Mealie](https://mealie.io) instance
- A Mealie API token (Settings → API Tokens)
- An [Anthropic API key](https://console.anthropic.com) (for nutrition and yield/time estimation)

No pip dependencies — uses only Python stdlib and `curl`.

## Setup

1. Clone this repo:
   ```bash
   git clone https://github.com/yourusername/mealie-enrich
   cd mealie-enrich
   ```

2. Generate a Mealie API token at: **Your Mealie → Settings → API Tokens → Create**

3. Copy `.env.example` to `.env` and fill in your values:
   ```bash
   cp .env.example .env
   ```
   ```
   MEALIE_URL=https://your-mealie-instance.com
   MEALIE_TOKEN=your-mealie-api-token
   ANTHROPIC_API_KEY=your-anthropic-api-key
   ```

4. Export the variables in your shell. The easiest way is to add them permanently to `~/.zshrc` (Mac) or `~/.bashrc` (Linux):
   ```bash
   echo 'export MEALIE_URL="https://your-mealie-instance.com"' >> ~/.zshrc
   echo 'export MEALIE_TOKEN="your-mealie-api-token"' >> ~/.zshrc
   echo 'export ANTHROPIC_API_KEY="your-anthropic-api-key"' >> ~/.zshrc
   source ~/.zshrc
   ```
   Or export them just for the current session:
   ```bash
   export MEALIE_URL="https://your-mealie-instance.com"
   export MEALIE_TOKEN="your-mealie-api-token"
   export ANTHROPIC_API_KEY="your-anthropic-api-key"
   ```

> **Note:** All scripts read credentials from environment variables. If you see `0 recipes` or empty results, your env vars are not set — run `echo $MEALIE_URL` to verify.

## Usage

### Run everything (recommended)

```bash
python3 mealie_enrich.py
```

Runs all steps in order. Skips anything already enriched. Safe to re-run anytime — progress is saved to `mealie_enrich_progress.json`.

### Run a single step

```bash
python3 mealie_enrich.py --step tags
python3 mealie_enrich.py --step tools
python3 mealie_enrich.py --step ingredients
python3 mealie_enrich.py --step nutrition
python3 mealie_enrich.py --step yield_times
python3 mealie_enrich.py --step cookbooks
```

### Individual scripts

Useful for initial bulk enrichment or running standalone:

| Script | Description |
|---|---|
| `mealie_audit.py` | Generates a JSON report of gaps in your library |
| `mealie_tag_push.py` | Pushes pre-built tag/category assignments |
| `mealie_tools_push.py` | Pushes pre-built tool assignments |
| `mealie_parse_ingredients.py` | Parses and links all ingredient lines to Foods database |
| `mealie_nutrition.py` | Fills missing nutrition data via AI estimation |
| `mealie_yield_times.py` | Fills missing yield/servings and prep/cook times via AI |
| `mealie_cookbooks.py` | Creates/updates dynamic cookbooks |
| `mealie_fetch_full.py` | Fetches full recipe details including instruction text |
| `mealie_fetch_ingredients.py` | Fetches ingredient data for analysis |

## Cookbooks

Cookbooks are created with dynamic filters and update automatically as you add new recipes:

| Cookbook | Filter |
|---|---|
| **Method** | |
| Instant Pot | Tagged `instant-pot` or `pressure-cooker` |
| Quick Recipes | Tagged `quick` |
| Easy Recipes | Tagged `weeknight` or `comfort-food` |
| **Nutrition** | |
| Low Calorie | Under 400 calories per serving |
| High Protein | 25g or more protein per serving |
| Low Carb | Under 20g carbs per serving (keto-friendly) |
| **Diet** | |
| Vegetarian | Tagged `vegetarian` |
| Vegan | Tagged `vegan` |
| Mediterranean | Tagged `salmon`, `seafood`, `greek`, or `middle-eastern` |
| Healthy Recipes | Tagged `vegetarian`, `vegan`, or `salad` |

The three nutrition-based cookbooks (Low Calorie, High Protein, Low Carb) automatically grow as the nutrition script fills in more recipes.

## Tag taxonomy

### Cuisine
Korean · Japanese · Indian · Thai · Italian · Mexican · American · Middle Eastern · Vietnamese · Chinese · Filipino · Greek · Moroccan · Caribbean · Pakistani · Indonesian · Persian · Spanish · Irish · German · French · African

### Method
Instant Pot · Slow Cooker · Sheet Pan · One Pot · Grilled · Air Fryer · Pressure Cooker · Stir Fry · No Cook

### Protein
Chicken · Beef · Pork · Salmon · Shrimp · Lamb · Seafood · Turkey · Eggs · Vegetarian · Vegan · Tofu

### Other
Quick · Weeknight · Spicy · Meal Prep · Holiday · Pasta · Noodles · Rice · Tacos · Sandwich · Meatballs · Curry · BBQ · Comfort Food

## Tools detected

Equipment and utensils detected automatically from instruction text:

**Equipment:** Instant Pot · Pressure Cooker · Slow Cooker · Air Fryer · Sheet Pan · Dutch Oven · Cast Iron Skillet · Wok · Grill · Blender · Immersion Blender · Food Processor · Stand Mixer · Skillet · Stockpot · Saucepan · Bundt Pan · Baking Dish · Mortar and Pestle · Steamer · Rice Cooker

**Utensils:** Whisk · Wooden Spoon · Spatula · Tongs · Ladle · Colander · Cutting Board · Chef's Knife · Box Grater · Microplane · Mandoline · Rolling Pin · Pastry Brush · Thermometer · Mixing Bowl · Zester · Peeler · Spider/Skimmer · Salad Spinner · Kitchen Shears · Meat Mallet · Wire Rack · Parchment Paper · Aluminum Foil · Plastic Wrap

## Notes

- **Nutrition and yield/time estimates** are AI-generated approximations — useful for planning, not clinical use.
- The tag/category and tool assignments embedded in the push scripts were generated for a specific recipe library. For new recipes, `mealie_enrich.py` detects tools automatically from instructions. Tag classification for genuinely new recipes falls back to skipping — contributions welcome.
- Ingredient parsing uses Mealie's built-in NLP parser. Quality depends on how well-formatted your ingredient lines are.
- After running the ingredient parser, units are also created in Mealie's Units database and linked to ingredients, enabling accurate recipe scaling.

## Contributing

PRs welcome. Particularly interested in:
- AI-powered tag classification for new recipes not in the embedded dataset
- Additional cookbook templates
- Support for `requests` library as an alternative to `curl`
- A proper CLI with `argparse` and `--dry-run` support

## License

MIT
