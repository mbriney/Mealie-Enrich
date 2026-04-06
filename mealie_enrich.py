#!/usr/bin/env python3
"""
Mealie New Recipe Enricher
Run this whenever you add new recipes to Mealie.
It will skip anything already enriched and only process what's new.

Steps:
  1. Tags & Categories  — classify cuisine, method, protein, etc.
  2. Tools              — detect equipment from instruction text
  3. Ingredients        — parse and link to Foods database
  4. Nutrition          — estimate calories/macros via AI
  5. Cookbooks          — create/update dynamic cookbooks

Usage: python3 mealie_enrich.py
       python3 mealie_enrich.py --step tags        (run one step only)
       python3 mealie_enrich.py --step tools
       python3 mealie_enrich.py --step ingredients
       python3 mealie_enrich.py --step nutrition
       python3 mealie_enrich.py --step yield_times
       python3 mealie_enrich.py --step cookbooks
"""

import json, subprocess, time, os, sys, re
from urllib.parse import quote_plus

MEALIE_URL = os.environ.get("MEALIE_URL", "https://your-mealie-instance.com")
TOKEN = os.environ.get("MEALIE_TOKEN", "YOUR_MEALIE_API_TOKEN")
HEADERS = ["-H", f"Authorization: Bearer {TOKEN}", "-H", "Content-Type: application/json"]
PROGRESS_FILE = "mealie_enrich_progress.json"

# ─────────────────────────────────────────────
# CORE API HELPERS
# ─────────────────────────────────────────────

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

def api_put(path, payload):
    r = subprocess.run(["curl", "-s", "-X", "PUT"] + HEADERS +
                       ["--data", json.dumps(payload), MEALIE_URL + path],
                       capture_output=True, text=True, timeout=15)
    if not r.stdout.strip(): return {}
    try: return json.loads(r.stdout)
    except: return {}

def fetch_all_slugs():
    page, slugs = 1, []
    while True:
        data = api_get(f"/api/recipes?page={page}&perPage=100")
        items = data.get("items", [])
        slugs.extend([(i["slug"], i["name"]) for i in items])
        if len(items) < 100 or not data.get("next"): break
        page += 1
    return slugs

def name_to_slug(name):
    return name.lower().replace(" & ", "-").replace(" ", "-").replace("'", "").replace("/", "-").replace("&", "")

def load_progress():
    if os.path.exists(PROGRESS_FILE):
        with open(PROGRESS_FILE) as f: return json.load(f)
    return {
        "tags": {"done": []},
        "tools": {"done": []},
        "ingredients": {"done": []},
        "nutrition": {"done": []},
    }

def save_progress(p):
    with open(PROGRESS_FILE, "w") as f: json.dump(p, f, indent=2)



# ─────────────────────────────────────────────
# DATA: TAG/CATEGORY CLASSIFICATIONS (654 recipes)
# ─────────────────────────────────────────────

CLASSIFICATIONS = [
  ("10-minute-zaru-soba-cold-soba-noodles", ["Dinner","Lunch"], ["Japanese","Noodles","Quick","Vegetarian"]),
  ("spicy-sweet-and-sour-fried-eggs-in-10-minutes", ["Breakfast","Lunch"], ["Eggs","Quick","Spicy"]),
  ("lazy-day-cinnamon-bundt-cake-recipe", ["Dessert"], ["Dessert","American"]),
  ("quick-turkey-chili", ["Soup & Stew"], ["Turkey","American","Quick","Comfort Food"]),
  ("layered-tortilla-kebab-skewers", ["Dinner"], ["Beef","Grilled","Middle Eastern","Spicy"]),
  ("smashed-gyozas-recipe-by-tasty", ["Appetizer","Dinner"], ["Japanese","Pork","Quick"]),
  ("roasted-brussels-sprouts", ["Side Dish"], ["Vegetarian","American","Quick"]),
  ("peach-balsamic-grilled-chicken", ["Dinner"], ["Chicken","Grilled","American"]),
  ("mussels-recipe-in-garlic-wine-broth", ["Dinner","Appetizer"], ["Seafood","Italian","Quick"]),
  ("keema-palak-ground-chicken-and-spinach-curry", ["Dinner"], ["Indian","Chicken","Curry","Spicy"]),
  ("sausage-and-peppers-pasta-with-broccoli", ["Dinner"], ["Italian","Pasta","Pork"]),
  ("chicken-yakhni-pulao-pakistani-chicken-and-rice", ["Dinner"], ["Pakistani","Chicken","Rice"]),
  ("korean-bbq-style-meatballs", ["Dinner","Appetizer"], ["Korean","Beef","Meatballs","BBQ"]),
  ("cold-noodles-with-zucchini-1", ["Dinner","Lunch"], ["Noodles","Vegetarian","Quick"]),
  ("cold-tomato-and-kimchi-soba-noodle-soup", ["Lunch","Dinner"], ["Korean","Japanese","Noodles","Vegetarian"]),
  ("cozy-italian-meatball-soup-with-kale-and-lemon", ["Soup & Stew"], ["Italian","Beef","Meatballs","Soup"]),
  ("ginger-miso-chuck-roast", ["Dinner"], ["Japanese","Beef","One Pot"]),
  ("creamy-tuscan-chicken-pasta", ["Dinner"], ["Italian","Chicken","Pasta"]),
  ("stick-of-butter-chicken-and-rice", ["Dinner"], ["American","Chicken","Rice","Comfort Food"]),
  ("gochujang-caramel-cookies", ["Dessert"], ["Korean","Dessert"]),
  ("roasted-chicken-with-fish-sauce-butter", ["Dinner"], ["Vietnamese","Chicken"]),
  ("jalapeno-grilled-pork-chops", ["Dinner"], ["American","Pork","Grilled","Spicy"]),
  ("gochugaru-salmon-with-crispy-rice", ["Dinner"], ["Korean","Salmon","Rice","Spicy"]),
  ("gochujang-potato-stew", ["Dinner","Soup & Stew"], ["Korean","Vegetarian","Spicy"]),
  ("sheet-pan-gochujang-chicken-and-roasted-vegetables", ["Dinner"], ["Korean","Chicken","Sheet Pan","Spicy"]),
  ("tuna-crunch-sandwiches", ["Lunch"], ["American","Seafood","Sandwich","Quick"]),
  ("braised-pork-with-leeks-and-mushrooms", ["Dinner"], ["American","Pork","One Pot"]),
  ("gertrudes-key-lime-pound-cake", ["Dessert"], ["Dessert","American"]),
  ("savory-beef-and-bowtie-pasta-in-alfredo-sauce", ["Dinner"], ["American","Beef","Pasta","Comfort Food"]),
  ("creamy-linguine-with-savory-beef-and-garlic-butter-sauce", ["Dinner"], ["Italian","Beef","Pasta"]),
  ("chewy-lemon-cookies", ["Dessert"], ["Dessert","American"]),
  ("lamb-meatballs-with-spiced-tomato-sauce", ["Dinner"], ["Middle Eastern","Lamb","Meatballs"]),
  ("tikka-masala-chicken-sandwich", ["Lunch","Dinner"], ["Indian","Chicken","Sandwich","Curry"]),
  ("tandoori-chicken-burgers", ["Dinner","Lunch"], ["Indian","Chicken","Grilled"]),
  ("beef-fried-rice", ["Dinner","Lunch"], ["Chinese","Beef","Rice","Stir Fry"]),
  ("pasta-primavera-with-asparagus-and-peas", ["Dinner"], ["Italian","Pasta","Vegetarian"]),
  ("pollo-a-la-pina-pineapple-chicken", ["Dinner"], ["Mexican","Chicken","Spicy"]),
  ("yakamein", ["Soup & Stew"], ["American","Beef","Noodles","Soup"]),
  ("spicy-cucumbers-with-mint-scallions-and-crushed-peanuts", ["Salad","Side Dish"], ["Chinese","Vegetarian","Spicy","No Cook"]),
  ("pad-krapow-gai-thai-basil-chicken", ["Dinner"], ["Thai","Chicken","Stir Fry","Spicy","Quick"]),
  ("rios-spicy-chicken-wings", ["Appetizer","Dinner"], ["American","Chicken","Spicy"]),
  ("rice-noodles-with-spicy-pork-and-herbs", ["Dinner"], ["Vietnamese","Pork","Noodles","Spicy"]),
  ("cauliflower-chaat-for-one", ["Snack","Appetizer"], ["Indian","Vegetarian","Spicy","Quick"]),
  ("pepper-steak-and-celery-stir-fry-with-lemon", ["Dinner"], ["Chinese","Beef","Stir Fry","Quick"]),
  ("ginger-dill-salmon", ["Dinner"], ["Salmon","Quick"]),
  ("keema-spiced-ground-meat", ["Dinner"], ["Indian","Beef","Spicy","Curry"]),
  ("quinoa-and-broccoli-spoon-salad", ["Salad","Lunch"], ["Vegetarian","Quick"]),
  ("roasted-broccoli-and-whipped-tofu-with-chile-crisp-crunch", ["Side Dish","Dinner"], ["Chinese","Tofu","Vegetarian","Spicy"]),
  ("grilled-steak-with-sauce-rof", ["Dinner"], ["African","Beef","Grilled"]),
  ("mojo-chicken-with-pineapple", ["Dinner"], ["Caribbean","Chicken","Grilled"]),
  ("sabzi-polo-herbed-rice-with-tahdig", ["Side Dish","Dinner"], ["Persian","Rice","Vegetarian"]),
  ("salad-e-shirazi-persian-cucumber-tomato-and-onion-salad", ["Salad"], ["Persian","Vegetarian","No Cook","Quick"]),
  ("spiced-chicken-and-rice-with-cardamom-and-cinnamon", ["Dinner"], ["Middle Eastern","Chicken","Rice"]),
  ("shrimp-fried-rice", ["Dinner","Lunch"], ["Chinese","Shrimp","Rice","Stir Fry","Quick"]),
  ("spicy-tuna-salad-with-crispy-rice", ["Lunch","Dinner"], ["Japanese","Seafood","Rice","Spicy"]),
  ("spicy-turkey-stir-fry-with-crisp-garlic-and-ginger", ["Dinner"], ["Turkey","Stir Fry","Spicy","Quick"]),
  ("ginger-scallion-chicken-and-rice", ["Dinner"], ["Chinese","Chicken","Rice","Quick"]),
  ("soy-sauce-noodles-with-cabbage-and-fried-eggs", ["Dinner","Lunch"], ["Chinese","Noodles","Eggs","Vegetarian","Quick"]),
  ("broccoli-rabe-pesto-pasta", ["Dinner"], ["Italian","Pasta","Vegetarian"]),
  ("sheet-pan-quesadillas", ["Dinner","Lunch"], ["Mexican","Chicken","Sheet Pan","Quick"]),
  ("crispy-gnocchi-with-spinach-and-feta", ["Dinner"], ["Italian","Vegetarian","Quick"]),
  ("creamy-asparagus-pasta-with-peas-and-mint", ["Dinner"], ["Italian","Pasta","Vegetarian"]),
  ("lemony-orzo-with-asparagus-and-garlic-bread-crumbs", ["Dinner","Side Dish"], ["Italian","Pasta","Vegetarian"]),
  ("collard-greens", ["Side Dish"], ["American","Vegetarian","Comfort Food"]),
  ("smothered-chicken", ["Dinner"], ["American","Chicken","Comfort Food"]),
  ("bbq-pepper-shrimp", ["Dinner"], ["American","Shrimp","BBQ","Spicy"]),
  ("lazy-daisy-cake", ["Dessert"], ["Dessert","American"]),
  ("cauliflower-shawarma-with-spicy-tahini", ["Dinner","Lunch"], ["Middle Eastern","Vegetarian","Spicy"]),
  ("miso-butter-chicken-with-grapefruit", ["Dinner"], ["Japanese","Chicken"]),
  ("stir-fried-cabbage-and-pork-in-fish-sauce-butter", ["Dinner"], ["Vietnamese","Pork","Stir Fry","Quick"]),
  ("sausage-and-barley-soup-with-greens", ["Soup & Stew"], ["American","Pork","Soup"]),
  ("ramen-with-charred-scallions-green-beans-and-chile-oil", ["Dinner"], ["Japanese","Noodles","Vegetarian","Spicy"]),
  ("chicken-biryani", ["Dinner"], ["Indian","Chicken","Rice"]),
  ("salpicon-de-pescado-spicy-citrus-marinated-fish", ["Dinner","Appetizer"], ["Mexican","Seafood","Spicy"]),
  ("jjajangmyeon-black-bean-noodles", ["Dinner"], ["Korean","Pork","Noodles"]),
  ("chicken-jalfrezi", ["Dinner"], ["Indian","Chicken","Curry","Spicy"]),
  ("mongolian-beef", ["Dinner"], ["Chinese","Beef","Quick"]),
  ("rice-noodles-with-egg-drop-gravy", ["Dinner","Lunch"], ["Chinese","Eggs","Noodles","Quick"]),
  ("roast-tarragon-cognac-chicken", ["Dinner"], ["French","Chicken"]),
  ("honey-soy-braised-pork-with-lime-and-ginger", ["Dinner"], ["Chinese","Pork"]),
  ("smashed-beef-kebab-with-cucumber-yogurt-1", ["Dinner"], ["Middle Eastern","Beef","Grilled"]),
  ("chicken-cobbler", ["Dinner"], ["American","Chicken","Comfort Food"]),
  ("five-spice-roasted-carrots-with-toasted-almonds", ["Side Dish"], ["Chinese","Vegetarian"]),
  ("cod-celery-and-potato-stew-with-coconut-and-herbs", ["Dinner","Soup & Stew"], ["Seafood","One Pot"]),
  ("chicken-and-chickpea-tray-bake", ["Dinner"], ["Middle Eastern","Chicken","Sheet Pan"]),
  ("asian-sesame-seared-or-grilled-tuna-gluten-free", ["Dinner"], ["Japanese","Seafood","Grilled","Quick"]),
  ("cabbage-with-spiced-rum-butter-and-scallions", ["Side Dish"], ["American","Vegetarian","Quick"]),
  ("herby-skillet-chicken-with-greens", ["Dinner"], ["American","Chicken","Quick"]),
  ("fresh-spring-rolls", ["Appetizer","Snack"], ["Vietnamese","Vegetarian","No Cook"]),
  ("hoisin-peanut-shrimp-and-slaw", ["Dinner","Lunch"], ["Chinese","Shrimp","Quick"]),
  ("smashed-beef-kebab-with-cucumber-yogurt", ["Dinner"], ["Middle Eastern","Beef","Grilled"]),
  ("kimchi-napjak-mandu-flat-dumplings", ["Appetizer","Dinner"], ["Korean","Pork"]),
  ("chile-oil-wontons", ["Appetizer","Dinner"], ["Chinese","Pork","Spicy","Quick"]),
  ("nasi-biryani", ["Dinner"], ["Indonesian","Rice","Chicken"]),
  ("singaporean-chicken-curry", ["Dinner"], ["Chinese","Chicken","Curry"]),
  ("chicken-lo-mein", ["Dinner"], ["Chinese","Chicken","Noodles","Stir Fry"]),
  ("garlic-braised-chicken", ["Dinner"], ["American","Chicken","One Pot"]),
  ("chicken-and-red-lentil-soup-with-lemony-yogurt", ["Soup & Stew"], ["Indian","Chicken","Soup"]),
  ("mexican-7-layer-dip", ["Appetizer","Snack"], ["Mexican","Vegetarian","No Cook","Quick"]),
  ("award-winning-healthy-turkey-instant-pot-chili", ["Soup & Stew"], ["American","Turkey","Instant Pot","Soup"]),
  ("one-pot-beans-greens-and-grains", ["Dinner"], ["American","Vegetarian","One Pot"]),
  ("pozole-verde", ["Soup & Stew"], ["Mexican","Pork","Soup"]),
  ("plantains-with-jammy-tomatoes-and-eggs", ["Dinner","Breakfast"], ["Caribbean","Vegetarian","Eggs"]),
  ("malaay-qumbe-coconut-fish-curry", ["Dinner"], ["African","Seafood","Curry"]),
  ("egg-salad", ["Lunch","Snack"], ["American","Eggs","Quick","No Cook"]),
  ("kimchi-and-potato-hash-with-eggs", ["Breakfast","Dinner"], ["Korean","Eggs","Quick"]),
  ("orange-beef", ["Dinner"], ["Chinese","Beef","Stir Fry"]),
  ("sloppy-joes-recipe", ["Dinner","Lunch"], ["American","Beef","Sandwich","Comfort Food"]),
  ("easy-chimichangas", ["Dinner"], ["Mexican","Chicken","Comfort Food"]),
  ("mississippi-roast", ["Dinner"], ["American","Beef","Slow Cooker","Comfort Food"]),
  ("marsala-chicken-meatballs", ["Dinner"], ["Italian","Chicken","Meatballs"]),
  ("vegetable-pajeon-korean-scallion-pancakes-with-vegetables", ["Appetizer","Snack"], ["Korean","Vegetarian"]),
  ("apple-galette", ["Dessert"], ["Dessert","American"]),
  ("eli-zabars-egg-salad-sandwich", ["Lunch"], ["American","Eggs","Sandwich","Quick"]),
  ("one-pot-chicken-and-lentils", ["Dinner"], ["Indian","Chicken","One Pot"]),
  ("charred-cabbage-with-miso-browned-butter", ["Side Dish"], ["Japanese","Vegetarian","Quick"]),
  ("gochujang-shrimp-pasta", ["Dinner"], ["Korean","Shrimp","Pasta","Spicy"]),
  ("skillet-chicken-with-black-beans-rice-and-chiles", ["Dinner"], ["Mexican","Chicken","Rice","Spicy"]),
  ("baked-tamarind-fish", ["Dinner"], ["Indian","Seafood"]),
  ("buffalo-cauliflower", ["Appetizer","Snack"], ["American","Vegetarian","Spicy"]),
  ("baked-apple-cider-doughnuts", ["Dessert","Snack"], ["Dessert","American"]),
  ("chile-crisp-shrimp-and-green-beans", ["Dinner"], ["Chinese","Shrimp","Stir Fry","Spicy","Quick"]),
  ("farro-with-salmon-cucumber-radicchio-and-dill", ["Dinner","Lunch"], ["Salmon","Salad"]),
  ("crispy-rice-with-dill-and-runny-eggs", ["Dinner","Lunch"], ["Eggs","Rice","Quick"]),
  ("spicy-soy-braised-short-ribs", ["Dinner"], ["Korean","Beef","Spicy"]),
  ("sweet-and-sour-cauliflower", ["Dinner","Side Dish"], ["Chinese","Vegetarian"]),
  ("lemony-shrimp-and-bean-stew", ["Dinner","Soup & Stew"], ["Shrimp","One Pot","Quick"]),
  ("one-pot-chicken-and-rice-with-ginger", ["Dinner"], ["Chicken","Rice","One Pot","Quick"]),
  ("holiday-gingerbread-cake-with-molasses-whipped-cream", ["Dessert"], ["Dessert","Holiday","American"]),
  ("caramelized-kimchi-baked-potatoes", ["Dinner","Side Dish"], ["Korean","Vegetarian"]),
  ("chinese-smashed-cucumbers-with-sesame-oil-and-garlic", ["Salad","Side Dish"], ["Chinese","Vegetarian","No Cook","Quick"]),
  ("roasted-cauliflower-salad-with-halloumi-and-lemon", ["Salad","Dinner"], ["Middle Eastern","Vegetarian"]),
  ("kale-sauce-pasta", ["Dinner"], ["Italian","Pasta","Vegetarian","Quick"]),
  ("pork-meatballs-with-ginger-and-fish-sauce", ["Dinner"], ["Vietnamese","Pork","Meatballs"]),
  ("pasta-with-andouille-sausage-beans-and-greens", ["Dinner"], ["American","Pork","Pasta"]),
  ("instant-pot-herb-garlic-roast-chicken-with-potatoes-duo-crisp-classic", ["Dinner"], ["Chicken","Instant Pot","American"]),
  ("air-fryer-curly-zucchini-fries", ["Side Dish","Snack"], ["Air Fryer","Vegetarian","Quick"]),
  ("air-fryer-apple-chips-recipe", ["Snack"], ["Air Fryer","Vegetarian","Quick"]),
  ("air-fryer-kale-chips", ["Snack"], ["Air Fryer","Vegetarian","Quick"]),
  ("instant-pot-air-fryer-chicken-wings", ["Appetizer","Dinner"], ["Chicken","Instant Pot","Air Fryer"]),
  ("citrus-salmon-recipe", ["Dinner"], ["Salmon","Quick"]),
  ("skillet-ginger-chicken-with-apricots-1", ["Dinner"], ["Chicken","Quick"]),
  ("best-black-bean-soup", ["Soup & Stew"], ["American","Vegetarian","Soup"]),
  ("mie-goreng", ["Dinner"], ["Indonesian","Noodles","Quick"]),
  ("miso-leeks-with-white-beans", ["Side Dish","Dinner"], ["Japanese","Vegetarian"]),
  ("sheet-pan-harissa-salmon-with-potatoes-and-citrus", ["Dinner"], ["Salmon","Sheet Pan","Middle Eastern"]),
  ("smashed-cucumber-avocado-and-shrimp-salad", ["Salad","Lunch"], ["Shrimp","No Cook","Quick"]),
  ("one-pot-turmeric-coconut-rice-with-greens", ["Dinner","Side Dish"], ["Vegetarian","Rice","One Pot"]),
  ("red-cabbage-salad-with-orange-vinaigrette", ["Salad"], ["Vegetarian","No Cook","Quick"]),
  ("sour-cream-pound-cake", ["Dessert"], ["Dessert","American"]),
  ("nam-prik-ong-lasagna", ["Dinner"], ["Thai","Italian","Pasta","Pork"]),
  ("saag-paneer-lasagna", ["Dinner"], ["Indian","Italian","Pasta","Vegetarian"]),
  ("crispy-shrimp-cakes-with-chile-lime-mayo", ["Dinner","Appetizer"], ["Shrimp","Spicy"]),
  ("lemony-pasta-with-braised-white-beans", ["Dinner"], ["Italian","Pasta","Vegetarian"]),
  ("momofukus-bo-ssam", ["Dinner"], ["Korean","Pork","Meal Prep"]),
  ("caramelized-brussels-sprouts-pasta-with-toasted-chickpeas", ["Dinner"], ["Italian","Pasta","Vegetarian"]),
  ("cagaar-spinach-stew-1", ["Soup & Stew","Dinner"], ["African","Vegetarian","Soup"]),
  ("spicy-slow-roasted-salmon-with-cucumbers-and-feta", ["Dinner"], ["Salmon","Spicy"]),
  ("skillet-chicken-with-couscous-lemon-and-halloumi", ["Dinner"], ["Middle Eastern","Chicken","Quick"]),
  ("lemony-chicken-feta-meatball-soup-with-spinach", ["Soup & Stew"], ["Greek","Chicken","Meatballs","Soup"]),
  ("beef-tenderloin", ["Dinner"], ["American","Beef","Holiday"]),
  ("tomato-and-mozzarella-bites", ["Appetizer","Snack"], ["Italian","Vegetarian","No Cook","Quick"]),
  ("shrimp-curry-potstickers", ["Appetizer","Dinner"], ["Shrimp","Curry"]),
  ("lauren-conrad-s-brie-apple-tart", ["Appetizer","Dessert"], ["American","Vegetarian"]),
  ("whipped-ricotta-three-ways", ["Appetizer","Snack"], ["Italian","Vegetarian","Quick","No Cook"]),
  ("chorizo-and-manchego-crostini", ["Appetizer"], ["Spanish","Pork","Quick"]),
  ("ranch-croquettes", ["Appetizer","Snack"], ["American","Quick"]),
  ("beef-empanadas", ["Appetizer","Dinner"], ["Mexican","Beef"]),
  ("cranberry-baked-brie", ["Appetizer"], ["American","Vegetarian","Holiday"]),
  ("gingery-shrimp-toasts", ["Appetizer"], ["Chinese","Shrimp","Quick"]),
  ("parthian-chicken", ["Dinner"], ["Persian","Chicken"]),
  ("instant-pot-shipwreck-stew", ["Soup & Stew","Dinner"], ["American","Beef","Instant Pot","Comfort Food"]),
  ("instant-pot-korean-beef-tacos", ["Dinner"], ["Korean","Beef","Instant Pot","Tacos"]),
  ("chili-garlic-instant-pot-noodles", ["Dinner"], ["Chinese","Noodles","Instant Pot","Spicy","Quick"]),
  ("instant-pot-short-rib-ragu", ["Dinner"], ["Italian","Beef","Instant Pot","Pasta"]),
  ("instant-pot-pasta-with-meatballs", ["Dinner"], ["Italian","Beef","Instant Pot","Pasta","Meatballs"]),
  ("instant-pot-buffalo-chicken-tacos", ["Dinner"], ["American","Chicken","Instant Pot","Tacos","Spicy"]),
  ("everything-greek-pork-pitas", ["Dinner","Lunch"], ["Greek","Pork","Sandwich"]),
  ("instant-pot-hawaiian-chicken-tacos-with-jalapeno-ranch-slaw", ["Dinner"], ["American","Chicken","Instant Pot","Tacos","Spicy"]),
  ("the-best-chicken-tinga-tacos", ["Dinner"], ["Mexican","Chicken","Tacos"]),
  ("spicy-peanut-soup-with-sweet-potato-kale", ["Soup & Stew"], ["African","Vegetarian","Vegan","Spicy"]),
  ("instant-pot-spicy-short-rib-noodle-soup", ["Soup & Stew"], ["Korean","Beef","Instant Pot","Noodles","Spicy"]),
  ("instant-pot-turkey-bean-soup", ["Soup & Stew"], ["American","Turkey","Instant Pot"]),
  ("easy-braised-chicken-drumsticks-in-tomatillo-sauce-instant-pot-slow-cooker-or-stove-top", ["Dinner"], ["Mexican","Chicken","Instant Pot","Slow Cooker"]),
  ("honey-teriyaki-drumsticks", ["Dinner"], ["Japanese","Chicken","Quick"]),
  ("pressure-cooker-stewed-chicken-with-corn-pollo-guisado-con-maiz", ["Dinner"], ["Caribbean","Chicken","Pressure Cooker"]),
  ("navy-bean-bacon-and-spinach-soup-pressure-cooker-slow-cooker-or-stove-top", ["Soup & Stew"], ["American","Pork","Pressure Cooker"]),
  ("unstuffed-cabbage-bowls", ["Dinner"], ["American","Beef","Quick","Comfort Food"]),
  ("instant-pot-chicken-tikka-masala-with-cauliflower-and-peas", ["Dinner"], ["Indian","Chicken","Instant Pot","Curry"]),
  ("instant-pot-turkey-meatball-and-ditalini-soup", ["Soup & Stew"], ["Italian","Turkey","Instant Pot","Meatballs"]),
  ("moroccan-meatballs", ["Dinner"], ["Moroccan","Beef","Meatballs"]),
  ("seattle-smoked-salmon-chowder", ["Soup & Stew"], ["American","Salmon"]),
  ("red-lentil-soup", ["Soup & Stew"], ["Middle Eastern","Vegetarian","Vegan"]),
  ("instant-pot-corned-beef-and-cabbage-1", ["Dinner"], ["Irish","Beef","Instant Pot"]),
  ("chicken-dal-curry", ["Dinner","Soup & Stew"], ["Indian","Chicken","Curry"]),
  ("dominican-beans", ["Side Dish","Dinner"], ["Caribbean","Vegetarian","Vegan"]),
  ("instant-pot-bolognese", ["Dinner"], ["Italian","Beef","Instant Pot","Pasta"]),
  ("ropa-vieja-instant-pot-or-dutch-oven", ["Dinner"], ["Cuban","Beef","Instant Pot"]),
  ("buffalo-chicken-lettuce-wraps-slow-cooker-instant-pot", ["Dinner","Lunch"], ["American","Chicken","Slow Cooker","Instant Pot","Spicy"]),
  ("salisbury-steak-meatballs-instant-pot-stove-top-slow-cooker", ["Dinner"], ["American","Beef","Meatballs","Comfort Food","Instant Pot"]),
  ("instant-pot-lobster-tails", ["Dinner"], ["Seafood","Instant Pot"]),
  ("instant-pot-chicken-fajitas-1", ["Dinner"], ["Mexican","Chicken","Instant Pot"]),
  ("instant-pot-sausage-and-kale-pasta", ["Dinner"], ["Italian","Pork","Instant Pot","Pasta"]),
  ("pressure-cooker-wild-boar-ragu-ragu-di-cinghiale", ["Dinner"], ["Italian","Pork","Pressure Cooker","Pasta"]),
  ("pressure-cooker-cochinita-pibil-yucatecan-pit-cooked-pork", ["Dinner"], ["Mexican","Pork","Pressure Cooker"]),
  ("pressure-cooker-lamb-shanks", ["Dinner"], ["Lamb","Pressure Cooker"]),
  ("pressure-cooker-pork-and-cider-stew", ["Soup & Stew","Dinner"], ["Irish","Pork","Pressure Cooker"]),
  ("pressure-cooker-beef-carbonnade", ["Dinner","Soup & Stew"], ["Beef","Pressure Cooker"]),
  ("pressure-cooker-beer-braised-flank-steak-tacos", ["Dinner"], ["Mexican","Beef","Pressure Cooker","Tacos"]),
  ("pressure-cooker-italian-sunday-gravy", ["Dinner"], ["Italian","Beef","Pork","Pressure Cooker"]),
  ("pressure-cooker-shredded-chicken-in-black-mole-sauce", ["Dinner"], ["Mexican","Chicken","Pressure Cooker"]),
  ("instant-pot-jerk-ribs", ["Dinner"], ["Caribbean","Pork","Instant Pot","Spicy","BBQ"]),
  ("instant-pot-lamb-youvetsi-greek-lamb-stew-with-orzo", ["Soup & Stew","Dinner"], ["Greek","Lamb","Instant Pot"]),
  ("instant-pot-chickpea-and-chorizo-tacos", ["Dinner"], ["Spanish","Pork","Instant Pot","Tacos"]),
  ("instant-pot-black-eyed-peas-and-collard-greens", ["Side Dish","Dinner"], ["American","Vegetarian","Instant Pot"]),
  ("instant-pot-chicken-paprikash-recipe-with-boneless-chicken-thighs", ["Dinner"], ["Chicken","Instant Pot"]),
  ("pressure-cooker-chinese-red-cooked-chicken-thighs", ["Dinner"], ["Chinese","Chicken","Pressure Cooker"]),
  ("pressure-cooker-chicken-tacos-tinga-de-pollo", ["Dinner"], ["Mexican","Chicken","Pressure Cooker","Tacos"]),
  ("instant-pot-beef-and-black-eyed-pea-stew", ["Soup & Stew","Dinner"], ["American","Beef","Instant Pot"]),
  ("instant-pot-pepper-steak-recipe", ["Dinner"], ["American","Beef","Instant Pot"]),
  ("instant-pot-chicken-drumsticks-with-potatoes", ["Dinner"], ["Chicken","Instant Pot","American"]),
  ("pressure-cooker-cannellini-beans-with-bacon-swiss-chard-and-pasta", ["Dinner"], ["Italian","Pork","Pressure Cooker","Pasta"]),
  ("instant-pot-meatball-soup-recipe", ["Soup & Stew"], ["Italian","Beef","Instant Pot","Meatballs"]),
  ("instant-pot-prik-king-pork-curry", ["Dinner"], ["Thai","Pork","Instant Pot","Curry","Spicy"]),
  ("instant-pot-beef-stew-with-spanish-smoked-paprika", ["Soup & Stew","Dinner"], ["Beef","Instant Pot"]),
  ("instant-pot-beef-brisket-recipe", ["Dinner"], ["American","Beef","Instant Pot","BBQ"]),
  ("instant-pot-apple-ribs", ["Dinner"], ["American","Pork","Instant Pot","BBQ"]),
  ("instant-pot-flank-steak-recipe", ["Dinner"], ["American","Beef","Instant Pot"]),
  ("pressure-cooker-texas-red-chili-recipe", ["Soup & Stew"], ["American","Beef","Pressure Cooker","Spicy"]),
  ("instant-pot-thai-yellow-curry-recipe", ["Dinner"], ["Thai","Chicken","Instant Pot","Curry"]),
  ("instant-pot-sloppy-top-round-sandwiches-with-certified-angus-beef-r", ["Dinner","Lunch"], ["American","Beef","Instant Pot","Sandwich","Comfort Food"]),
  ("pressure-cooker-beef-brisket-enchiladas-with-red-chile-sauce", ["Dinner"], ["Mexican","Beef","Pressure Cooker"]),
  ("instant-pot-barbecue-beef-sandwich-recipe", ["Dinner","Lunch"], ["American","Beef","Instant Pot","Sandwich","BBQ"]),
  ("instant-pot-goat-curry-recipe", ["Dinner"], ["Indian","Lamb","Instant Pot","Curry","Spicy"]),
  ("instant-pot-chinese-pork-meatballs-lions-head-meatballs", ["Dinner"], ["Chinese","Pork","Instant Pot","Meatballs"]),
  ("instant-pot-lemon-pepper-wings", ["Appetizer","Dinner"], ["American","Chicken","Instant Pot"]),
  ("instant-pot-chicken-wings-recipe", ["Appetizer","Dinner"], ["American","Chicken","Instant Pot"]),
  ("instant-pot-brown-rice-jambalaya", ["Dinner"], ["American","Shrimp","Pork","Instant Pot","Rice"]),
  ("pressure-cooker-lentil-sausage-soup", ["Soup & Stew"], ["American","Pork","Pressure Cooker"]),
  ("instant-pot-meatball-recipe", ["Dinner"], ["Italian","Beef","Instant Pot","Meatballs"]),
  ("instant-pot-cajun-pinto-beans", ["Side Dish","Dinner"], ["American","Vegetarian","Instant Pot"]),
  ("instant-pot-rustic-rotisserie-chicken-potato-leek-soup", ["Soup & Stew"], ["American","Chicken","Instant Pot"]),
  ("instant-pot-day-after-thanksgiving-turkey-soup-with-mashed-potato-dumplings", ["Soup & Stew"], ["American","Turkey","Instant Pot","Holiday"]),
  ("instant-pot-venison-chili", ["Soup & Stew"], ["American","Instant Pot"]),
  ("instant-pot-15-bean-soup-recipe", ["Soup & Stew"], ["American","Vegetarian","Instant Pot"]),
  ("pressure-cooker-umbrian-lentils-and-sausage", ["Dinner"], ["Italian","Pork","Pressure Cooker"]),
  ("instant-pot-beef-short-rib-tacos-with-dried-chile-pepper-sauce", ["Dinner"], ["Mexican","Beef","Instant Pot","Tacos","Spicy"]),
  ("instant-pot-birria-tacos-recipe", ["Dinner"], ["Mexican","Beef","Instant Pot","Tacos","Spicy"]),
  ("instant-pot-easy-braised-oxtail", ["Dinner"], ["Caribbean","Beef","Instant Pot"]),
  ("instant-pot-thai-panang-curry-with-beef", ["Dinner"], ["Thai","Beef","Instant Pot","Curry","Spicy"]),
  ("pressure-cooker-korean-bbq-pork-lettuce-wraps", ["Dinner","Lunch"], ["Korean","Pork","Pressure Cooker","BBQ"]),
  ("instant-pot-provencal-beef-stew-recipe", ["Soup & Stew","Dinner"], ["French","Beef","Instant Pot"]),
  ("instant-pot-turkey-thighs-with-thanksgiving-flavors", ["Dinner"], ["American","Turkey","Instant Pot","Holiday"]),
  ("instant-pot-collard-greens-with-bacon", ["Side Dish"], ["American","Pork","Instant Pot"]),
  ("instant-pot-chili-mac-recipe", ["Dinner"], ["American","Beef","Instant Pot","Pasta","Comfort Food"]),
  ("instant-pot-stuffed-bell-peppers-recipe", ["Dinner"], ["American","Beef","Instant Pot","Comfort Food"]),
  ("instant-pot-miso-ramen", ["Soup & Stew","Dinner"], ["Japanese","Pork","Instant Pot","Noodles"]),
  ("pressure-cooker-italian-meat-sauce", ["Dinner"], ["Italian","Beef","Pork","Pressure Cooker","Pasta"]),
  ("instant-pot-beef-and-barley-soup", ["Soup & Stew"], ["American","Beef","Instant Pot"]),
  ("instant-pot-chinese-beef-noodle-soup-with-short-ribs", ["Soup & Stew"], ["Chinese","Beef","Instant Pot","Noodles"]),
  ("instant-pot-japanese-curry-recipe", ["Dinner"], ["Japanese","Chicken","Instant Pot","Curry"]),
  ("instant-pot-chashu-pork-shoulder-japanese-braised-pork", ["Dinner"], ["Japanese","Pork","Instant Pot"]),
  ("instant-pot-japanese-egg-salad-sandwich-tamago-sando", ["Lunch","Breakfast"], ["Japanese","Eggs","Instant Pot","Sandwich"]),
  ("pressure-cooker-asian-zing-chicken-wings-from-frozen", ["Appetizer","Dinner"], ["Chicken","Pressure Cooker","Spicy"]),
  ("instant-pot-jamaican-beef-stew", ["Soup & Stew","Dinner"], ["Caribbean","Beef","Instant Pot"]),
  ("instant-pot-white-turkey-chili-recipe-with-dried-white-beans", ["Soup & Stew"], ["American","Turkey","Instant Pot"]),
  ("pressure-cooker-7-hour-leg-of-lamb-in-90-minutes", ["Dinner"], ["Lamb","Pressure Cooker"]),
  ("instant-pot-carne-guisada-tacos", ["Dinner"], ["Mexican","Beef","Instant Pot","Tacos"]),
  ("instant-pot-thai-shrimp-curry-with-red-curry-paste", ["Dinner"], ["Thai","Shrimp","Instant Pot","Curry","Spicy"]),
  ("instant-pot-ham", ["Dinner"], ["American","Pork","Instant Pot","Holiday"]),
  ("instant-pot-shredded-chicken", ["Dinner"], ["American","Chicken","Instant Pot","Meal Prep"]),
  ("instant-pot-pinto-beans", ["Side Dish"], ["American","Vegetarian","Instant Pot"]),
  ("instant-pot-chicken-noodle-soup", ["Soup & Stew"], ["American","Chicken","Instant Pot","Noodles","Comfort Food"]),
  ("instant-pot-meatloaf", ["Dinner"], ["American","Beef","Instant Pot","Comfort Food"]),
  ("instant-pot-chicken-wings", ["Appetizer","Dinner"], ["American","Chicken","Instant Pot"]),
  ("instant-pot-chicken-and-dumplings", ["Soup & Stew","Dinner"], ["American","Chicken","Instant Pot","Comfort Food"]),
  ("instant-pot-beef-stroganoff", ["Dinner"], ["American","Beef","Instant Pot","Pasta","Comfort Food"]),
  ("instant-pot-bbq-chicken", ["Dinner"], ["American","Chicken","Instant Pot","BBQ"]),
  ("instant-pot-country-style-ribs", ["Dinner"], ["American","Pork","Instant Pot","BBQ"]),
  ("instant-pot-chicken-and-rice", ["Dinner"], ["American","Chicken","Instant Pot","Rice"]),
  ("instant-pot-corned-beef-and-cabbage", ["Dinner"], ["Irish","Beef","Instant Pot"]),
  ("instant-pot-butter-chicken-1", ["Dinner"], ["Indian","Chicken","Instant Pot","Curry"]),
  ("instant-pot-salsa-chicken", ["Dinner"], ["Mexican","Chicken","Instant Pot"]),
  ("instant-pot-brisket", ["Dinner"], ["American","Beef","Instant Pot","BBQ"]),
  ("instant-pot-pho", ["Soup & Stew"], ["Vietnamese","Beef","Instant Pot","Noodles"]),
  ("instant-pot-pulled-pork-2-0", ["Dinner"], ["American","Pork","Instant Pot","BBQ"]),
  ("instant-pot-mac-and-cheese-1", ["Dinner"], ["American","Instant Pot","Pasta","Comfort Food"]),
  ("instant-pot-beef-stew-1", ["Soup & Stew","Dinner"], ["American","Beef","Instant Pot","Comfort Food"]),
  ("instant-pot-roast-beef", ["Dinner"], ["American","Beef","Instant Pot","Comfort Food"]),
  ("instant-pot-ribs-1", ["Dinner"], ["American","Pork","Instant Pot","BBQ"]),
  ("instant-pot-chili", ["Soup & Stew"], ["American","Beef","Instant Pot"]),
  ("instant-pot-pot-roast", ["Dinner"], ["American","Beef","Instant Pot","Comfort Food"]),
  ("turkey-chili", ["Soup & Stew"], ["American","Turkey"]),
  ("seared-shrimp-with-chard-chiles-and-ginger", ["Dinner"], ["Shrimp","Quick","Spicy"]),
  ("pumpkin-peanut-rice-balls-with-maafe", ["Dinner","Appetizer"], ["African","Vegetarian","Rice"]),
  ("ssamjang-pork-meatballs", ["Dinner","Appetizer"], ["Korean","Pork","Meatballs","Spicy"]),
  ("craig-claibornes-smothered-chicken", ["Dinner"], ["American","Chicken","Comfort Food"]),
  ("meskouta-moroccan-orange-cake", ["Dessert"], ["Moroccan","Dessert"]),
  ("vegan-dan-dan-noodles-with-eggplant", ["Dinner"], ["Chinese","Vegan","Vegetarian","Noodles","Spicy"]),
  ("instant-pot-sausage-pasta-recipe", ["Dinner"], ["Italian","Pork","Instant Pot","Pasta"]),
  ("vegetable-yakisoba", ["Dinner"], ["Japanese","Vegetarian","Noodles","Stir Fry","Quick"]),
  ("one-pot-chicken-and-rice-with-caramelized-lemon", ["Dinner"], ["Chicken","Rice","One Pot","Quick"]),
  ("sausage-and-peppers", ["Dinner"], ["Italian","Pork","Quick"]),
  ("braised-white-beans-and-greens-with-parmesan", ["Dinner","Side Dish"], ["Italian","Vegetarian"]),
  ("bistec-a-la-yucateca-tacos-yucatan-steak-tacos", ["Dinner"], ["Mexican","Beef","Tacos","Grilled"]),
  ("fish-tacos-recipe-with-best-fish-taco-sauce", ["Dinner"], ["Mexican","Seafood","Tacos"]),
  ("nasi-goreng-ayam-indonesian-chicken-fried-rice", ["Dinner"], ["Indonesian","Chicken","Rice","Stir Fry"]),
  ("oyakodon-chicken-and-egg-rice-bowl", ["Dinner","Lunch"], ["Japanese","Chicken","Eggs","Rice","Quick"]),
  ("panang-curry", ["Dinner"], ["Thai","Beef","Curry","Spicy"]),
  ("prosciutto-and-melon-salad", ["Salad","Appetizer"], ["Italian","Pork","No Cook","Quick"]),
  ("lemon-bundt-cake", ["Dessert"], ["Dessert","American"]),
  ("yakitori-style-salmon-with-scallions-and-zucchini", ["Dinner"], ["Japanese","Salmon","Grilled"]),
  ("peach-cucumber-and-mozzarella-salad-with-gochujang-vinaigrette", ["Salad","Appetizer"], ["Korean","Vegetarian","No Cook"]),
  ("lazi-ji-chongqing-chicken-with-chiles", ["Dinner"], ["Chinese","Chicken","Spicy"]),
  ("instant-pot-korean-short-ribs", ["Dinner"], ["Korean","Beef","Instant Pot"]),
  ("mango-slaw", ["Salad","Side Dish"], ["Vegetarian","No Cook","Quick"]),
  ("dumpling-and-smashed-cucumber-salad-with-peanut-sauce", ["Salad","Lunch"], ["Chinese","Vegetarian"]),
  ("one-pot-mushroom-and-ginger-rice", ["Dinner","Side Dish"], ["Japanese","Vegetarian","Rice","One Pot"]),
  ("bill-blasss-meatloaf", ["Dinner"], ["American","Beef","Comfort Food"]),
  ("grilled-lemongrass-pork-1", ["Dinner"], ["Vietnamese","Pork","Grilled"]),
  ("chan-chan-yaki-miso-butter-salmon", ["Dinner"], ["Japanese","Salmon"]),
  ("smashed-cucumber-and-chicken-salad", ["Salad","Lunch"], ["Chinese","Chicken","No Cook"]),
  ("west-indian-kedgeree-coconut-curry-rice-with-cod", ["Dinner"], ["Caribbean","Seafood","Rice","Curry"]),
  ("grilled-shrimp-with-spicy-slaw", ["Dinner"], ["American","Shrimp","Grilled","Spicy"]),
  ("sticky-miso-salmon-bowl-1", ["Dinner"], ["Japanese","Salmon","Rice"]),
  ("fresh-tomato-basil-and-prosciutto-pasta", ["Dinner"], ["Italian","Pork","Pasta","Quick"]),
  ("pork-bulgogi-with-spring-vegetables", ["Dinner"], ["Korean","Pork","Stir Fry"]),
  ("cold-noodles-with-zucchini", ["Dinner","Lunch"], ["Noodles","Vegetarian","Quick"]),
  ("fall-off-the-bone-instant-pot-ribs", ["Dinner"], ["American","Pork","Instant Pot","BBQ"]),
  ("smacked-cucumber-quick-kimchi", ["Side Dish","Snack"], ["Korean","Vegetarian","No Cook","Quick"]),
  ("citrusy-couscous-salad-with-broccoli-and-feta", ["Salad","Lunch"], ["Vegetarian","Quick"]),
  ("sticky-miso-salmon-bowl", ["Dinner"], ["Japanese","Salmon","Rice"]),
  ("bok-choy-instant-pot-recipe", ["Side Dish"], ["Chinese","Vegetarian","Instant Pot","Quick"]),
  ("tajin-grilled-chicken", ["Dinner"], ["Mexican","Chicken","Grilled"]),
  ("one-pot-ratatouille-pasta-1", ["Dinner"], ["Italian","Vegetarian","Pasta","One Pot"]),
  ("creamy-coconut-lime-rice-with-peanuts", ["Side Dish","Dinner"], ["Vegetarian","Rice"]),
  ("roasted-salmon-with-miso-rice-and-ginger-scallion-vinaigrette", ["Dinner"], ["Japanese","Salmon","Rice"]),
  ("spicy-cumin-lamb-burgers", ["Dinner"], ["Middle Eastern","Lamb","Grilled","Spicy"]),
  ("hara-masala-murgh-green-masala-chicken", ["Dinner"], ["Indian","Chicken","Curry","Spicy"]),
  ("chicken-and-rice-with-scallion-ginger-sauce", ["Dinner"], ["Chinese","Chicken","Rice"]),
  ("honey-garlic-chicken", ["Dinner"], ["American","Chicken","Quick"]),
  ("one-pot-ratatouille-pasta", ["Dinner"], ["Italian","Vegetarian","Pasta","One Pot"]),
  ("garlicky-chicken-sandwiches-with-red-cabbage-slaw", ["Dinner","Lunch"], ["American","Chicken","Sandwich","Quick"]),
  ("tuna-mayo-rice-bowl", ["Lunch","Dinner"], ["Japanese","Seafood","Rice","Quick","No Cook"]),
  ("joojeh-kabab-ba-holu-saffron-chicken-kababs-with-peaches", ["Dinner"], ["Persian","Chicken","Grilled"]),
  ("instant-pot-eastern-carolina-bbq-pulled-pork", ["Dinner"], ["American","Pork","Instant Pot","BBQ"]),
  ("watermelon-salad-with-feta-mint", ["Salad","Appetizer"], ["Vegetarian","No Cook","Quick"]),
  ("one-pot-spaghetti-with-cherry-tomatoes-and-kale", ["Dinner"], ["Italian","Vegetarian","Pasta","One Pot","Quick"]),
  ("charred-bok-choy-and-cannellini-bean-salad", ["Salad","Side Dish"], ["Chinese","Vegetarian","Quick"]),
  ("cold-noodle-salad-with-spicy-peanut-sauce", ["Lunch","Dinner"], ["Chinese","Noodles","Vegetarian","Spicy"]),
  ("scotcheroos", ["Dessert","Snack"], ["Dessert","American"]),
  ("pan-seared-asparagus-with-cashews-1", ["Side Dish"], ["Vegetarian","Quick"]),
  ("one-pan-pork-chops-with-feta-snap-peas-and-mint", ["Dinner"], ["Greek","Pork","Quick"]),
  ("sheet-pan-roasted-salmon-with-pea-pesto", ["Dinner"], ["Salmon","Sheet Pan"]),
  ("meatloaf", ["Dinner"], ["American","Beef","Comfort Food"]),
  ("pearl-couscous-with-creamy-feta-and-chickpeas-1", ["Dinner","Lunch"], ["Middle Eastern","Vegetarian"]),
  ("lemon-bars", ["Dessert"], ["Dessert","American"]),
  ("chile-roasted-chicken-with-honey-lemon-and-feta", ["Dinner"], ["Middle Eastern","Chicken","Spicy"]),
  ("salted-margarita-bars", ["Dessert"], ["Dessert","American"]),
  ("easy-grilled-chicken-poke-bowls", ["Dinner","Lunch"], ["Chicken","Grilled","Rice"]),
  ("sticky-gochujang-chicken", ["Dinner"], ["Korean","Chicken","Spicy"]),
  ("salmon-crudo-with-soy-lime-dressing", ["Appetizer","Dinner"], ["Japanese","Salmon","No Cook"]),
  ("bang-bang-salmon-bowls", ["Dinner"], ["Salmon","Rice","Spicy"]),
  ("speedy-smash-dumpling-tacos", ["Dinner"], ["Pork","Tacos","Quick"]),
  ("smash-banh-mi-tacos", ["Dinner"], ["Vietnamese","Pork","Tacos"]),
  ("pan-roasted-fish-fillets-with-herb-butter", ["Dinner"], ["Seafood","Quick","American"]),
  ("chicken-galbi-noodle-salad", ["Dinner","Lunch"], ["Korean","Chicken","Noodles"]),
  ("sweet-tea-brined-roast-chicken", ["Dinner"], ["American","Chicken"]),
  ("no-bake-mango-lime-cheesecake", ["Dessert"], ["Dessert","No Cook"]),
  ("slow-cooker-chicken-ragu-with-herbed-ricotta", ["Dinner"], ["Italian","Chicken","Slow Cooker","Pasta"]),
  ("glazed-lamb-meatballs-with-golden-raisins-and-pine-nuts", ["Dinner","Appetizer"], ["Middle Eastern","Lamb","Meatballs"]),
  ("gingery-meatballs-in-tomato-sauce", ["Dinner"], ["American","Beef","Meatballs"]),
  ("chicken-katsu", ["Dinner"], ["Japanese","Chicken"]),
  ("spaghetti-al-limone-with-shrimp", ["Dinner"], ["Italian","Shrimp","Pasta","Quick"]),
  ("pan-seared-asparagus-with-cashews", ["Side Dish"], ["Vegetarian","Quick"]),
  ("thai-inspired-cucumber-mango-salad", ["Salad","Side Dish"], ["Thai","Vegetarian","No Cook","Quick"]),
  ("spring-chicken-with-mushroom-and-lemon", ["Dinner"], ["American","Chicken","Quick"]),
  ("creamy-white-beans-with-herb-oil", ["Side Dish","Appetizer"], ["Italian","Vegetarian"]),
  ("grilled-lemongrass-pork", ["Dinner"], ["Vietnamese","Pork","Grilled"]),
  ("spicy-sesame-noodles-with-chicken-and-peanuts", ["Dinner","Lunch"], ["Chinese","Chicken","Noodles","Spicy"]),
  ("irish-tacos", ["Dinner"], ["Irish","Beef","Tacos"]),
  ("sticky-coconut-chicken-and-rice", ["Dinner"], ["Chicken","Rice"]),
  ("sheet-pan-chicken-with-potatoes-arugula-and-garlic-yogurt", ["Dinner"], ["Middle Eastern","Chicken","Sheet Pan"]),
  ("curry-udon", ["Dinner","Soup & Stew"], ["Japanese","Noodles","Curry"]),
  ("crisp-gnocchi-with-sausage-and-peas", ["Dinner"], ["Italian","Pork","Quick"]),
  ("roasted-chicken-thighs-with-hot-honey-and-lime", ["Dinner"], ["American","Chicken","Spicy"]),
  ("one-pan-creamy-artichokes-and-peas", ["Dinner","Side Dish"], ["Italian","Vegetarian","Quick"]),
  ("shrimp-piccata-spaghetti", ["Dinner"], ["Italian","Shrimp","Pasta","Quick"]),
  ("harissa-honey-pork-tenderloin", ["Dinner"], ["Middle Eastern","Pork"]),
  ("baked-tomato-pasta-with-harissa-and-halloumi", ["Dinner"], ["Middle Eastern","Vegetarian","Pasta"]),
  ("gochujang-buttered-noodles", ["Dinner"], ["Korean","Noodles","Vegetarian","Quick","Spicy"]),
  ("pasta-with-spicy-sausage-broccoli-rabe-and-chickpeas", ["Dinner"], ["Italian","Pork","Pasta","Spicy"]),
  ("skillet-ginger-chicken-with-apricots", ["Dinner"], ["Chicken","Quick"]),
  ("pearl-couscous-with-creamy-feta-and-chickpeas", ["Dinner","Lunch"], ["Middle Eastern","Vegetarian"]),
  ("taverna-salad", ["Salad"], ["Greek","Vegetarian","No Cook","Quick"]),
  ("slow-cooker-honey-soy-braised-pork-with-lime-and-ginger", ["Dinner"], ["Chinese","Pork","Slow Cooker"]),
  ("turmeric-black-pepper-chicken-with-asparagus", ["Dinner"], ["Indian","Chicken","Quick"]),
  ("cagaar-spinach-stew", ["Soup & Stew","Dinner"], ["African","Vegetarian"]),
  ("lemony-pasta-with-asparagus-and-white-beans", ["Dinner"], ["Italian","Pasta","Vegetarian"]),
  ("one-pot-braised-chicken-with-coconut-milk-tomato-and-ginger", ["Dinner"], ["Indian","Chicken","One Pot","Curry"]),
  ("aloo-chicken", ["Dinner"], ["Indian","Chicken","Curry"]),
  ("instant-pot-chicken-fajitas", ["Dinner"], ["Mexican","Chicken","Instant Pot"]),
  ("slow-cooked-red-wine-beef-stew", ["Soup & Stew","Dinner"], ["American","Beef","Slow Cooker"]),
  ("lablabi-tunisian-chickpea-soup", ["Soup & Stew"], ["African","Vegetarian","Vegan","Spicy"]),
  ("moroccan-steamed-lamb-shoulder", ["Dinner"], ["Moroccan","Lamb"]),
  ("baek-kimchi-jjigae-white-kimchi-stew", ["Soup & Stew","Dinner"], ["Korean","Pork"]),
  ("pressure-cooker-vietnamese-caramel-pork-and-eggs", ["Dinner"], ["Vietnamese","Pork","Eggs","Pressure Cooker"]),
  ("pressure-cooker-chicken-tagine-with-butternut-squash", ["Dinner"], ["Moroccan","Chicken","Pressure Cooker"]),
  ("pressure-cooker-corned-beef-and-cabbage", ["Dinner"], ["Irish","Beef","Pressure Cooker"]),
  ("pressure-cooker-chicken-korma", ["Dinner"], ["Indian","Chicken","Pressure Cooker","Curry"]),
  ("salmon-with-potatoes-and-horseradish-tarragon-sauce", ["Dinner"], ["Salmon","American"]),
  ("instant-pot-chicken-lettuce-wraps", ["Dinner","Lunch"], ["Chinese","Chicken","Instant Pot","Quick"]),
  ("instant-pot-chicken-tagine", ["Dinner"], ["Moroccan","Chicken","Instant Pot"]),
  ("white-bean-chicken-chili", ["Soup & Stew"], ["American","Chicken"]),
  ("honey-balsamic-instant-pot-chicken", ["Dinner"], ["American","Chicken","Instant Pot"]),
  ("marry-me-tortellini", ["Dinner"], ["Italian","Pork","Pasta"]),
  ("pressure-cooker-coconut-curry-chicken", ["Dinner"], ["Indian","Chicken","Pressure Cooker","Curry"]),
  ("pressure-cooker-korean-soy-glazed-pork-belly", ["Dinner"], ["Korean","Pork","Pressure Cooker"]),
  ("pressure-cooker-indian-butter-shrimp", ["Dinner"], ["Indian","Shrimp","Pressure Cooker","Curry"]),
  ("pressure-cooker-white-bean-parmesan-soup", ["Soup & Stew"], ["Italian","Vegetarian","Pressure Cooker"]),
  ("pressure-cooker-vietnamese-caramel-salmon", ["Dinner"], ["Vietnamese","Salmon","Pressure Cooker"]),
  ("instant-pot-carrot-saffron-risotto", ["Dinner","Side Dish"], ["Italian","Vegetarian","Instant Pot","Rice"]),
  ("pressure-cooker-salsa-verde-chicken", ["Dinner"], ["Mexican","Chicken","Pressure Cooker"]),
  ("instant-pot-dakdori-tang", ["Soup & Stew","Dinner"], ["Korean","Chicken","Instant Pot"]),
  ("pressure-cooker-shrimp-biryani", ["Dinner"], ["Indian","Shrimp","Pressure Cooker","Rice"]),
  ("irish-cream-coffee-cake", ["Dessert","Breakfast"], ["Irish","Dessert"]),
  ("maple-baked-salmon", ["Dinner"], ["Salmon","American","Quick"]),
  ("jocon-chicken-and-tomatillo-stew", ["Soup & Stew","Dinner"], ["Mexican","Chicken"]),
  ("marry-me-chicken", ["Dinner"], ["Italian","Chicken"]),
  ("instant-pot-minestrone-soup-1", ["Soup & Stew"], ["Italian","Vegetarian","Instant Pot"]),
  ("slow-cooker-sweet-and-sour-chicken", ["Dinner"], ["Chinese","Chicken","Slow Cooker"]),
  ("slow-cooker-kung-pao-chicken-instant-pot-meal-prep-video", ["Dinner"], ["Chinese","Chicken","Slow Cooker","Instant Pot","Spicy","Meal Prep"]),
  ("instant-pot-beef-and-broccoli", ["Dinner"], ["Chinese","Beef","Instant Pot","Stir Fry"]),
  ("instant-pot-cashew-chicken", ["Dinner"], ["Chinese","Chicken","Instant Pot"]),
  ("irish-beef-stew", ["Soup & Stew"], ["Irish","Beef"]),
  ("pasta-e-fagioli-soup", ["Soup & Stew"], ["Italian","Pork"]),
  ("egg-roll-in-a-bowl", ["Dinner"], ["Chinese","Pork","Quick"]),
  ("best-southern-hoecakes", ["Breakfast","Side Dish"], ["American","Vegetarian"]),
  ("instant-pot-black-eyed-peas-with-collard-greens", ["Side Dish","Dinner"], ["American","Vegetarian","Instant Pot"]),
  ("instant-pot-green-beans-and-potatoes", ["Side Dish"], ["American","Vegetarian","Instant Pot"]),
  ("instant-pot-creamy-bacon-pasta", ["Dinner"], ["Italian","Pork","Instant Pot","Pasta"]),
  ("instant-pot-chicken-bacon-ranch-pasta", ["Dinner"], ["American","Chicken","Instant Pot","Pasta"]),
  ("instant-pot-zuppa-toscana-olive-garden-copycat", ["Soup & Stew"], ["Italian","Pork","Instant Pot"]),
  ("hot-buttered-cider-with-rum", ["Drinks"], ["Cocktail","Holiday","American"]),
  ("ultimate-grasshopper-cookies", ["Dessert"], ["Dessert","American"]),
  ("vegetarian-black-bean-chili", ["Soup & Stew"], ["American","Vegetarian","Vegan"]),
  ("vegetable-biryani-tehri", ["Dinner"], ["Indian","Vegetarian","Rice"]),
  ("vegan-african-peanut-stew-in-the-instant-pot-r", ["Soup & Stew","Dinner"], ["African","Vegan","Vegetarian","Instant Pot"]),
  ("valerio-s-pulled-pork-sandwich", ["Dinner","Lunch"], ["American","Pork","Sandwich","BBQ"]),
  ("the-instant-pot-5-5-5-method-will-change-your-life", ["Dinner"], ["American","Eggs","Instant Pot"]),
  ("the-best-instant-pot-r-soup-i-ve-ever-made", ["Soup & Stew"], ["American","Instant Pot"]),
  ("tea-infused-simple-syrup", ["Drinks"], ["Cocktail","Quick"]),
  ("sweet-tea-old-fashioned", ["Drinks"], ["Cocktail","American"]),
  ("sweet-and-spicy-asian-pork-tenderloin-in-the-instant-pot-r", ["Dinner"], ["Pork","Instant Pot","Spicy"]),
  ("sushi-bundt-cake-nadia-aidi", ["Dinner","Appetizer"], ["Japanese","Rice","Seafood"]),
  ("spicy-crunch-salad", ["Salad"], ["Vegetarian","Spicy","Quick","No Cook"]),
  ("smoky-tomato-white-bean-soup", ["Soup & Stew"], ["American","Vegetarian","Vegan"]),
  ("slow-cooker-pork-shoulder", ["Dinner"], ["American","Pork","Slow Cooker","BBQ"]),
  ("slow-cooker-louisiana-ribs", ["Dinner"], ["American","Pork","Slow Cooker","BBQ"]),
  ("slow-cooker-chicken-thighs", ["Dinner"], ["American","Chicken","Slow Cooker"]),
  ("slow-cooker-beef-broccoli", ["Dinner"], ["Chinese","Beef","Slow Cooker"]),
  ("slow-cooked-cashew-chicken", ["Dinner"], ["Chinese","Chicken","Slow Cooker"]),
  ("scalloped-potatoes", ["Side Dish"], ["American","Vegetarian","Comfort Food"]),
  ("sausage-broccoli-pasta", ["Dinner"], ["Italian","Pork","Pasta","Quick"]),
  ("rice-meatballs", ["Dinner","Appetizer"], ["Italian","Beef","Meatballs"]),
  ("reverse-seared-instant-pot-prime-rib-and-gravy", ["Dinner"], ["American","Beef","Instant Pot","Holiday"]),
  ("pressure-cooker-thai-sweet-chili-pork-bowls", ["Dinner"], ["Thai","Pork","Pressure Cooker","Spicy"]),
  ("pressure-cooker-thai-coconut-beef", ["Dinner"], ["Thai","Beef","Pressure Cooker"]),
  ("pressure-cooker-teriyaki-chicken", ["Dinner"], ["Japanese","Chicken","Pressure Cooker"]),
  ("pressure-cooker-spicy-pork-and-squash-ragu", ["Dinner"], ["Italian","Pork","Pressure Cooker","Spicy"]),
  ("pressure-cooker-smoked-salmon-pasta", ["Dinner"], ["Salmon","Pressure Cooker","Pasta"]),
  ("pressure-cooker-sauerbraten", ["Dinner"], ["German","Beef","Pressure Cooker"]),
  ("pressure-cooker-rigatoni-with-sausage-peas", ["Dinner"], ["Italian","Pork","Pressure Cooker","Pasta"]),
  ("pressure-cooker-ramen-recipe", ["Soup & Stew"], ["Japanese","Pork","Pressure Cooker","Noodles"]),
  ("pressure-cooker-pot-roast-hash", ["Breakfast","Dinner"], ["American","Beef","Pressure Cooker"]),
  ("pressure-cooker-pork-and-apple-curry", ["Dinner"], ["Pork","Pressure Cooker","Curry"]),
  ("pressure-cooker-orange-chipotle-chicken", ["Dinner"], ["Mexican","Chicken","Pressure Cooker","Spicy"]),
  ("pressure-cooker-lentil-stew", ["Soup & Stew"], ["Vegetarian","Pressure Cooker"]),
  ("pressure-cooker-kale-greens", ["Side Dish"], ["American","Vegetarian","Pressure Cooker"]),
  ("pressure-cooker-italian-turkey-breast", ["Dinner"], ["Italian","Turkey","Pressure Cooker"]),
  ("pressure-cooker-italian-sausage-kale-soup", ["Soup & Stew"], ["Italian","Pork","Pressure Cooker"]),
  ("pressure-cooker-italian-chicken-soup", ["Soup & Stew"], ["Italian","Chicken","Pressure Cooker"]),
  ("pressure-cooker-hoisin-meatballs", ["Dinner","Appetizer"], ["Chinese","Beef","Pressure Cooker","Meatballs"]),
  ("pressure-cooker-hearty-pork-black-bean-nachos", ["Appetizer","Snack"], ["Mexican","Pork","Pressure Cooker","Spicy"]),
  ("pressure-cooker-ham-cheddar-breakfast-casserole", ["Breakfast"], ["American","Pork","Eggs","Pressure Cooker"]),
  ("pressure-cooker-german-goulash", ["Soup & Stew","Dinner"], ["German","Beef","Pressure Cooker"]),
  ("pressure-cooker-garlic-dill-deviled-eggs", ["Appetizer","Snack"], ["American","Eggs","Pressure Cooker"]),
  ("pressure-cooker-curried-chicken-meatball-wraps", ["Dinner","Lunch"], ["Indian","Chicken","Pressure Cooker","Meatballs","Curry"]),
  ("pressure-cooker-cuban-pulled-pork-sandwiches", ["Dinner","Lunch"], ["Cuban","Pork","Pressure Cooker","Sandwich"]),
  ("pressure-cooker-chicken-bog", ["Dinner"], ["American","Chicken","Pressure Cooker","Rice"]),
  ("pressure-cooker-cheddar-bacon-ale-dip", ["Appetizer","Snack"], ["American","Pork","Pressure Cooker"]),
  ("pressure-cooker-butter-beans-with-beer-and-bacon", ["Side Dish","Dinner"], ["American","Pork","Pressure Cooker"]),
  ("pressure-cooker-black-eyed-peas-with-ham", ["Side Dish","Dinner"], ["American","Pork","Pressure Cooker"]),
  ("pressure-cooker-black-beans", ["Side Dish"], ["American","Vegetarian","Pressure Cooker"]),
  ("pressure-cooker-beer-braised-pulled-ham", ["Dinner"], ["American","Pork","Pressure Cooker","Sandwich"]),
  ("pressure-cooker-beef-osso-bucco", ["Dinner"], ["Italian","Beef","Pressure Cooker"]),
  ("pressure-cooker-beef-brisket-in-beer", ["Dinner"], ["American","Beef","Pressure Cooker"]),
  ("pressure-cooker-barbeque-chicken", ["Dinner"], ["American","Chicken","Pressure Cooker","BBQ"]),
  ("pressure-cooker-barbecued-beef-ribs", ["Dinner"], ["American","Beef","Pressure Cooker","BBQ"]),
  ("pressure-cooker-autumn-apple-chicken", ["Dinner"], ["American","Chicken","Pressure Cooker"]),
  ("pressure-cooker-apple-balsamic-chicken", ["Dinner"], ["American","Chicken","Pressure Cooker"]),
  ("new-mexico-green-chile-brisket-stew", ["Soup & Stew","Dinner"], ["American","Beef","Spicy"]),
  ("makhani-daal-buttery-lentils", ["Dinner","Side Dish"], ["Indian","Vegetarian"]),
  ("korean-beef-bulgogi-recipe-in-the-instant-pot", ["Dinner"], ["Korean","Beef","Instant Pot"]),
  ("jamaican-oxtail-with-broad-beans", ["Dinner"], ["Caribbean","Beef"]),
  ("instant-pot-zuppa-toscana-sausage-potato-soup", ["Soup & Stew"], ["Italian","Pork","Instant Pot"]),
  ("instant-pot-wings", ["Appetizer","Dinner"], ["American","Chicken","Instant Pot"]),
  ("instant-pot-whole-chicken", ["Dinner"], ["American","Chicken","Instant Pot"]),
  ("instant-pot-whiskey-and-honey-glazed-ham", ["Dinner"], ["American","Pork","Instant Pot","Holiday"]),
  ("instant-pot-thai-red-lentil-soup", ["Soup & Stew"], ["Thai","Vegetarian","Vegan","Instant Pot"]),
  ("instant-pot-thai-chicken-curry", ["Dinner"], ["Thai","Chicken","Instant Pot","Curry","Spicy"]),
  ("instant-pot-tex-mex-beef-stew", ["Soup & Stew","Dinner"], ["American","Beef","Instant Pot","Spicy"]),
  ("instant-pot-taco-pasta", ["Dinner"], ["Mexican","Beef","Instant Pot","Pasta"]),
  ("instant-pot-swedish-meatballs", ["Dinner"], ["Beef","Instant Pot","Meatballs","Comfort Food"]),
  ("instant-pot-split-pea-soup", ["Soup & Stew"], ["American","Pork","Instant Pot"]),
  ("instant-pot-spaghetti", ["Dinner"], ["Italian","Beef","Instant Pot","Pasta"]),
  ("instant-pot-soy-ginger-salmon", ["Dinner"], ["Japanese","Salmon","Instant Pot"]),
  ("instant-pot-soto-ayam", ["Soup & Stew"], ["Indonesian","Chicken","Instant Pot"]),
  ("instant-pot-short-ribs-with-roasted-seaweed-gremolata", ["Dinner"], ["Korean","Beef","Instant Pot"]),
  ("instant-pot-short-ribs-with-red-wine", ["Dinner"], ["Beef","Instant Pot"]),
  ("instant-pot-short-ribs", ["Dinner"], ["American","Beef","Instant Pot"]),
  ("instant-pot-sesame-chicken", ["Dinner"], ["Chinese","Chicken","Instant Pot"]),
  ("instant-pot-salisbury-steak-meatballs-with-video", ["Dinner"], ["American","Beef","Instant Pot","Meatballs","Comfort Food"]),
  ("instant-pot-rice", ["Side Dish"], ["Instant Pot","Rice","Quick"]),
  ("instant-pot-ribs", ["Dinner"], ["American","Pork","Instant Pot","BBQ"]),
  ("instant-pot-r-yardbird-chili-with-white-beans", ["Soup & Stew"], ["American","Chicken","Instant Pot"]),
  ("instant-pot-r-yankee-pot-roast", ["Dinner"], ["American","Beef","Instant Pot","Comfort Food"]),
  ("instant-pot-r-white-bean-soup-with-prosciutto", ["Soup & Stew"], ["Italian","Pork","Instant Pot"]),
  ("instant-pot-r-vegan-red-beans-and-rice", ["Dinner","Side Dish"], ["American","Vegan","Vegetarian","Instant Pot","Rice"]),
  ("instant-pot-r-tuscan-chicken-pasta", ["Dinner"], ["Italian","Chicken","Instant Pot","Pasta"]),
  ("instant-pot-r-turkey-chili", ["Soup & Stew"], ["American","Turkey","Instant Pot"]),
  ("instant-pot-r-traditional-dressing", ["Side Dish"], ["American","Instant Pot","Holiday"]),
  ("instant-pot-r-thai-style-green-curry-chicken", ["Dinner"], ["Thai","Chicken","Instant Pot","Curry","Spicy"]),
  ("instant-pot-r-tamales", ["Dinner"], ["Mexican","Pork","Instant Pot"]),
  ("instant-pot-r-swedish-meatballs", ["Dinner"], ["Beef","Instant Pot","Meatballs"]),
  ("instant-pot-r-spicy-beef-curry-stew", ["Soup & Stew","Dinner"], ["Indian","Beef","Instant Pot","Curry","Spicy"]),
  ("instant-pot-r-spanish-chicken-and-rice", ["Dinner"], ["Spanish","Chicken","Instant Pot","Rice"]),
  ("instant-pot-r-southern-style-green-beans-from-a-can", ["Side Dish"], ["American","Vegetarian","Instant Pot"]),
  ("instant-pot-r-salisbury-steak-with-onion-and-mushroom-gravy", ["Dinner"], ["American","Beef","Instant Pot","Comfort Food"]),
  ("instant-pot-r-red-thai-curry-chicken", ["Dinner"], ["Thai","Chicken","Instant Pot","Curry","Spicy"]),
  ("instant-pot-r-provencal-honey-lemon-chicken", ["Dinner"], ["French","Chicken","Instant Pot"]),
  ("instant-pot-r-protein-packed-vegetarian-chili", ["Soup & Stew"], ["American","Vegetarian","Instant Pot"]),
  ("instant-pot-r-pork-tenderloin", ["Dinner"], ["American","Pork","Instant Pot"]),
  ("instant-pot-r-pork-adobo", ["Dinner"], ["Filipino","Pork","Instant Pot"]),
  ("instant-pot-r-moroccan-chicken", ["Dinner"], ["Moroccan","Chicken","Instant Pot"]),
  ("instant-pot-r-mongolian-beef", ["Dinner"], ["Chinese","Beef","Instant Pot"]),
  ("instant-pot-r-mexican-quinoa", ["Dinner","Side Dish"], ["Mexican","Vegetarian","Instant Pot"]),
  ("instant-pot-r-mexican-chicken-and-rice-bowls", ["Dinner"], ["Mexican","Chicken","Instant Pot","Rice"]),
  ("instant-pot-r-meatloaf", ["Dinner"], ["American","Beef","Instant Pot","Comfort Food"]),
  ("instant-pot-r-lime-cilantro-rice", ["Side Dish"], ["Mexican","Vegetarian","Instant Pot","Rice"]),
  ("instant-pot-r-lentil-vegetable-soup", ["Soup & Stew"], ["Indian","Vegetarian","Vegan","Instant Pot"]),
  ("instant-pot-r-lentil-and-ham-soup", ["Soup & Stew"], ["American","Pork","Instant Pot"]),
  ("instant-pot-r-lemon-garlic-chicken", ["Dinner"], ["American","Chicken","Instant Pot"]),
  ("instant-pot-r-lebanese-lentil-soup-shorbat-adas", ["Soup & Stew"], ["Middle Eastern","Vegetarian","Vegan","Instant Pot"]),
  ("instant-pot-r-lamb-tagine-with-lentils", ["Dinner"], ["Moroccan","Lamb","Instant Pot"]),
  ("instant-pot-r-keto-chicken-and-kale-stew", ["Soup & Stew","Dinner"], ["American","Chicken","Instant Pot"]),
  ("instant-pot-r-indian-chicken-curry", ["Dinner"], ["Indian","Chicken","Instant Pot","Curry"]),
  ("instant-pot-r-honey-sriracha-glazed-ham", ["Dinner"], ["American","Pork","Instant Pot","Spicy"]),
  ("instant-pot-r-honey-mustard-salmon-from-frozen", ["Dinner"], ["Salmon","Instant Pot"]),
  ("instant-pot-r-honey-garlic-chicken", ["Dinner"], ["American","Chicken","Instant Pot"]),
  ("instant-pot-r-herbed-israeli-couscous", ["Side Dish","Dinner"], ["Middle Eastern","Vegetarian","Instant Pot"]),
  ("instant-pot-r-hawaii-style-shoyu-chicken-drumsticks", ["Dinner"], ["Chicken","Instant Pot"]),
  ("instant-pot-r-guinness-r-corned-beef", ["Dinner"], ["Irish","Beef","Instant Pot"]),
  ("instant-pot-r-ground-beef-stroganoff", ["Dinner"], ["American","Beef","Instant Pot","Pasta","Comfort Food"]),
  ("instant-pot-r-green-chili-chicken-and-rice", ["Dinner"], ["American","Chicken","Instant Pot","Rice","Spicy"]),
  ("instant-pot-r-general-tso-s-chicken", ["Dinner"], ["Chinese","Chicken","Instant Pot","Spicy"]),
  ("instant-pot-r-galbi-korean-style-short-ribs", ["Dinner"], ["Korean","Beef","Instant Pot"]),
  ("instant-pot-r-egg-roll-in-a-bowl", ["Dinner"], ["Chinese","Pork","Instant Pot","Quick"]),
  ("instant-pot-r-dijon-pork-chops", ["Dinner"], ["French","Pork","Instant Pot"]),
  ("instant-pot-r-crusty-no-knead-bread", ["Snack","Appetizer"], ["American","Vegetarian","Instant Pot"]),
  ("instant-pot-r-creamy-chicken-stew", ["Soup & Stew","Dinner"], ["American","Chicken","Instant Pot","Comfort Food"]),
  ("instant-pot-r-collard-greens", ["Side Dish"], ["American","Vegetarian","Instant Pot"]),
  ("instant-pot-r-chilorio", ["Dinner"], ["Mexican","Pork","Instant Pot"]),
  ("instant-pot-r-chile-verde", ["Dinner","Soup & Stew"], ["Mexican","Pork","Instant Pot","Spicy"]),
  ("instant-pot-r-chicken-risotto", ["Dinner"], ["Italian","Chicken","Instant Pot","Rice"]),
  ("instant-pot-r-chicken-posole-verde", ["Soup & Stew"], ["Mexican","Chicken","Instant Pot"]),
  ("instant-pot-r-chicken-enchiladas", ["Dinner"], ["Mexican","Chicken","Instant Pot"]),
  ("instant-pot-r-chicken-biryani", ["Dinner"], ["Indian","Chicken","Instant Pot","Rice"]),
  ("instant-pot-r-chicken-and-gravy", ["Dinner"], ["American","Chicken","Instant Pot","Comfort Food"]),
  ("instant-pot-r-chicken-and-farro-soup", ["Soup & Stew"], ["American","Chicken","Instant Pot"]),
  ("instant-pot-r-caldillo", ["Soup & Stew"], ["Mexican","Beef","Instant Pot"]),
  ("instant-pot-r-cajun-jambalaya", ["Dinner"], ["American","Shrimp","Pork","Instant Pot","Rice","Spicy"]),
  ("instant-pot-r-buckwheat-minestra", ["Soup & Stew"], ["Italian","Vegetarian","Instant Pot"]),
  ("instant-pot-r-brisket-barbacoa-with-poblano-peppers-and-onions", ["Dinner"], ["Mexican","Beef","Instant Pot","Spicy"]),
  ("instant-pot-r-beef-tips", ["Dinner"], ["American","Beef","Instant Pot","Comfort Food"]),
  ("instant-pot-r-beef-and-mushroom-stew", ["Soup & Stew","Dinner"], ["American","Beef","Instant Pot"]),
  ("instant-pot-r-beef-and-barley-soup", ["Soup & Stew"], ["American","Beef","Instant Pot"]),
  ("instant-pot-r-bang-bang-shrimp-pasta", ["Dinner"], ["American","Shrimp","Instant Pot","Pasta","Spicy"]),
  ("instant-pot-pumpkin-walnut-chili", ["Soup & Stew"], ["American","Vegetarian","Instant Pot"]),
  ("instant-pot-puerto-rican-pernil", ["Dinner"], ["Caribbean","Pork","Instant Pot"]),
  ("instant-pot-pozole-rojo", ["Soup & Stew"], ["Mexican","Pork","Instant Pot"]),
  ("instant-pot-pot-roast-recipe", ["Dinner"], ["American","Beef","Instant Pot","Comfort Food"]),
  ("instant-pot-pot-roast-potatoes", ["Dinner"], ["American","Beef","Instant Pot","Comfort Food"]),
  ("instant-pot-pork-tenderloin", ["Dinner"], ["American","Pork","Instant Pot"]),
  ("instant-pot-pork-loin", ["Dinner"], ["American","Pork","Instant Pot"]),
  ("instant-pot-pork-lettuce-wraps", ["Dinner","Lunch"], ["Chinese","Pork","Instant Pot","Quick"]),
  ("instant-pot-pork-chops-with-honey-garlic-sauce", ["Dinner"], ["American","Pork","Instant Pot"]),
  ("instant-pot-pasta-with-sausage", ["Dinner"], ["Italian","Pork","Instant Pot","Pasta"]),
  ("instant-pot-orange-chicken", ["Dinner"], ["Chinese","Chicken","Instant Pot"]),
  ("instant-pot-or-not-soy-ginger-pork-with-noodles-and-greens", ["Dinner"], ["Chinese","Pork","Instant Pot","Noodles"]),
  ("instant-pot-moroccan-lamb-stew-with-potatoes", ["Soup & Stew","Dinner"], ["Moroccan","Lamb","Instant Pot"]),
  ("instant-pot-minestrone-soup", ["Soup & Stew"], ["Italian","Vegetarian","Instant Pot"]),
  ("instant-pot-meatballs-with-marinara-sauce", ["Dinner"], ["Italian","Beef","Instant Pot","Meatballs"]),
  ("instant-pot-mashed-potatoes", ["Side Dish"], ["American","Vegetarian","Instant Pot","Quick"]),
  ("instant-pot-mac-and-cheese", ["Dinner"], ["American","Instant Pot","Pasta","Comfort Food"]),
  ("instant-pot-lentil-soup", ["Soup & Stew"], ["American","Vegetarian","Vegan","Instant Pot"]),
  ("instant-pot-lemon-frozen-chicken-with-orzo", ["Dinner"], ["American","Chicken","Instant Pot","Pasta"]),
  ("instant-pot-lemon-chicken-with-garlic", ["Dinner"], ["American","Chicken","Instant Pot"]),
  ("instant-pot-lamb-shanks", ["Dinner"], ["Lamb","Instant Pot"]),
  ("instant-pot-korean-beef", ["Dinner"], ["Korean","Beef","Instant Pot"]),
  ("instant-pot-ground-turkey-potato-stew", ["Soup & Stew","Dinner"], ["American","Turkey","Instant Pot"]),
  ("instant-pot-goulash", ["Soup & Stew","Dinner"], ["Beef","Instant Pot","Comfort Food"]),
  ("instant-pot-fall-off-the-bone-chicken", ["Dinner"], ["American","Chicken","Instant Pot"]),
  ("instant-pot-crispy-carnitas-with-chipotle-peach-salsa", ["Dinner"], ["Mexican","Pork","Instant Pot","Spicy"]),
  ("instant-pot-creamy-basil-chicken-and-tortellini", ["Dinner"], ["Italian","Chicken","Instant Pot","Pasta"]),
  ("instant-pot-cola-braised-short-ribs", ["Dinner"], ["American","Beef","Instant Pot"]),
  ("instant-pot-clam-chowder", ["Soup & Stew"], ["American","Seafood","Instant Pot"]),
  ("instant-pot-chicken-with-rice-and-peas", ["Dinner"], ["Caribbean","Chicken","Instant Pot","Rice"]),
  ("instant-pot-chicken-tortilla-soup", ["Soup & Stew"], ["Mexican","Chicken","Instant Pot"]),
  ("instant-pot-chicken-rice", ["Dinner"], ["American","Chicken","Instant Pot","Rice"]),
  ("instant-pot-chicken-cacciatore", ["Dinner"], ["Italian","Chicken","Instant Pot"]),
  ("instant-pot-chicken-and-broccoli-teriyaki-dump-dinner", ["Dinner"], ["Japanese","Chicken","Instant Pot"]),
  ("instant-pot-chicken-alfredo", ["Dinner"], ["Italian","Chicken","Instant Pot","Pasta"]),
  ("instant-pot-cauliflower-tikka-masala", ["Dinner"], ["Indian","Vegetarian","Instant Pot","Curry"]),
  ("instant-pot-carnitas", ["Dinner"], ["Mexican","Pork","Instant Pot"]),
  ("instant-pot-butter-chicken", ["Dinner"], ["Indian","Chicken","Instant Pot","Curry"]),
  ("instant-pot-brussels-sprouts", ["Side Dish"], ["American","Vegetarian","Instant Pot"]),
  ("instant-pot-beef-stew", ["Soup & Stew","Dinner"], ["American","Beef","Instant Pot","Comfort Food"]),
  ("instant-pot-beef-chili", ["Soup & Stew"], ["American","Beef","Instant Pot"]),
  ("instant-pot-beef-bourguignon", ["Dinner"], ["French","Beef","Instant Pot"]),
  ("instant-pot-beef-barley-soup", ["Soup & Stew"], ["American","Beef","Instant Pot"]),
  ("instant-pot-bang-bang-pasta", ["Dinner"], ["American","Shrimp","Instant Pot","Pasta","Spicy"]),
  ("instant-pot-balsamic-pork-tenderloin", ["Dinner"], ["American","Pork","Instant Pot"]),
  ("indian-goat-curry", ["Dinner"], ["Indian","Lamb","Curry","Spicy"]),
  ("honey-garlic-instant-pot-pork-tenderloin", ["Dinner"], ["American","Pork","Instant Pot"]),
  ("honey-garlic-instant-pot-chicken-breasts", ["Dinner"], ["American","Chicken","Instant Pot"]),
  ("healthier-instant-pot-coq-au-vin", ["Dinner"], ["French","Chicken","Instant Pot"]),
  ("finnish-salmon-soup-lohikeitto", ["Soup & Stew"], ["Salmon"]),
  ("easy-instant-pot-r-green-moong-dal", ["Dinner","Side Dish"], ["Indian","Vegetarian","Vegan","Instant Pot"]),
  ("easy-instant-pot-r-chicken-tikka-masala", ["Dinner"], ["Indian","Chicken","Instant Pot","Curry"]),
  ("cucumber-cooler-cocktails", ["Drinks"], ["Cocktail","Quick"]),
  ("crock-pot-spaghetti", ["Dinner"], ["Italian","Beef","Slow Cooker","Pasta"]),
  ("crock-pot-chicken-fajitas", ["Dinner"], ["Mexican","Chicken","Slow Cooker"]),
  ("crock-pot-chicken-drumsticks", ["Dinner"], ["American","Chicken","Slow Cooker"]),
  ("crock-pot-chicken-and-dumplings", ["Soup & Stew","Dinner"], ["American","Chicken","Slow Cooker","Comfort Food"]),
  ("creamy-instant-pot-chicken-noodles", ["Soup & Stew","Dinner"], ["American","Chicken","Instant Pot","Noodles","Comfort Food"]),
  ("ciabatta-stuffing-with-chestnuts-and-pancetta", ["Side Dish"], ["Italian","Pork","Holiday"]),
  ("chana-masala-instant-pot-or-stovetop", ["Dinner"], ["Indian","Vegetarian","Vegan","Instant Pot","Curry"]),
  ("cava-cucumber-mint-lime-recipe", ["Drinks"], ["Cocktail","Quick"]),
  ("cameron-s-ground-turkey-salsa-ranchera-for-tacos-and-burritos", ["Dinner"], ["Mexican","Turkey","Tacos"]),
  ("butternut-squash-risotto", ["Dinner","Side Dish"], ["Italian","Vegetarian","Rice"]),
  ("boneless-turkey-breast-in-the-instant-pot-r", ["Dinner"], ["American","Turkey","Instant Pot","Holiday"]),
  ("authentic-bangladeshi-beef-curry", ["Dinner"], ["Indian","Beef","Curry","Spicy"]),
  ("asian-pot-roast-in-an-instant-pot-r", ["Dinner"], ["Beef","Instant Pot"]),
]

# ─────────────────────────────────────────────
# DATA: TOOL ASSIGNMENTS (617 recipes)
# ─────────────────────────────────────────────

TOOL_ASSIGNMENTS = [
  ("10-minute-zaru-soba-cold-soba-noodles", ["Saucepan", "Colander", "Box Grater"]),
  ("lazy-day-cinnamon-bundt-cake-recipe", ["Stand Mixer", "Bundt Pan"]),
  ("quick-turkey-chili", ["Slow Cooker", "Dutch Oven"]),
  ("layered-tortilla-kebab-skewers", ["Cast Iron Skillet", "Grill", "Skillet", "Pastry Brush", "Zester"]),
  ("smashed-gyozas-recipe-by-tasty", ["Mixing Bowl"]),
  ("roasted-brussels-sprouts", ["Sheet Pan"]),
  ("peach-balsamic-grilled-chicken", ["Grill", "Pastry Brush", "Thermometer", "Mixing Bowl"]),
  ("keema-palak-ground-chicken-and-spinach-curry", ["Wok", "Box Grater"]),
  ("sausage-and-peppers-pasta-with-broccoli", ["Skillet", "Stockpot", "Wooden Spoon", "Colander", "Box Grater", "Mixing Bowl"]),
  ("chicken-yakhni-pulao-pakistani-chicken-and-rice", ["Box Grater", "Mixing Bowl"]),
  ("korean-bbq-style-meatballs", ["Sheet Pan", "Mixing Bowl"]),
  ("cold-noodles-with-zucchini-1", ["Skillet", "Cutting Board", "Mixing Bowl"]),
  ("cold-tomato-and-kimchi-soba-noodle-soup", ["Blender", "Food Processor", "Stockpot"]),
  ("cozy-italian-meatball-soup-with-kale-and-lemon", ["Sheet Pan", "Dutch Oven", "Ladle", "Box Grater", "Mixing Bowl", "Zester", "Spider/Skimmer", "Parchment Paper"]),
  ("ginger-miso-chuck-roast", ["Skillet", "Baking Dish", "Whisk", "Tongs", "Box Grater", "Mixing Bowl", "Aluminum Foil"]),
  ("creamy-tuscan-chicken-pasta", ["Cast Iron Skillet", "Skillet", "Colander", "Box Grater"]),
  ("stick-of-butter-chicken-and-rice", ["Baking Dish", "Box Grater", "Aluminum Foil"]),
  ("gochujang-caramel-cookies", ["Sheet Pan", "Whisk", "Spatula", "Mixing Bowl"]),
  ("roasted-chicken-with-fish-sauce-butter", ["Sheet Pan", "Saucepan", "Wooden Spoon"]),
  ("jalapeno-grilled-pork-chops", ["Slow Cooker", "Grill", "Food Processor", "Skillet", "Tongs", "Box Grater", "Mixing Bowl"]),
  ("gochugaru-salmon-with-crispy-rice", ["Cast Iron Skillet", "Skillet", "Wooden Spoon", "Spatula", "Tongs", "Mixing Bowl"]),
  ("gochujang-potato-stew", ["Dutch Oven", "Stockpot", "Meat Mallet"]),
  ("sheet-pan-gochujang-chicken-and-roasted-vegetables", ["Sheet Pan", "Chef's Knife", "Box Grater", "Mandoline", "Mixing Bowl"]),
  ("tuna-crunch-sandwiches", ["Mixing Bowl", "Peeler"]),
  ("braised-pork-with-leeks-and-mushrooms", ["Slow Cooker", "Dutch Oven", "Mixing Bowl"]),
  ("gertrudes-key-lime-pound-cake", ["Bundt Pan", "Whisk", "Mixing Bowl", "Zester", "Wire Rack"]),
  ("savory-beef-and-bowtie-pasta-in-alfredo-sauce", ["Skillet", "Stockpot", "Colander", "Box Grater"]),
  ("creamy-linguine-with-savory-beef-and-garlic-butter-sauce", ["Skillet", "Stockpot", "Saucepan", "Colander", "Box Grater"]),
  ("chewy-lemon-cookies", ["Sheet Pan", "Stand Mixer", "Wooden Spoon", "Mixing Bowl", "Zester", "Wire Rack", "Parchment Paper"]),
  ("lamb-meatballs-with-spiced-tomato-sauce", ["Food Processor", "Saucepan", "Baking Dish", "Mixing Bowl"]),
  ("tikka-masala-chicken-sandwich", ["Skillet", "Thermometer"]),
  ("tandoori-chicken-burgers", ["Grill", "Box Grater", "Mixing Bowl"]),
  ("beef-fried-rice", ["Skillet", "Whisk", "Tongs", "Mixing Bowl"]),
  ("pasta-primavera-with-asparagus-and-peas", ["Skillet", "Stockpot", "Colander", "Box Grater", "Mixing Bowl"]),
  ("pollo-a-la-pina-pineapple-chicken", ["Blender", "Immersion Blender", "Skillet", "Saucepan", "Cutting Board"]),
  ("yakamein", ["Dutch Oven", "Saucepan", "Mixing Bowl"]),
  ("spicy-cucumbers-with-mint-scallions-and-crushed-peanuts", ["Rolling Pin", "Mixing Bowl"]),
  ("pad-krapow-gai-thai-basil-chicken", ["Wok", "Skillet"]),
  ("rios-spicy-chicken-wings", ["Sheet Pan", "Saucepan", "Box Grater", "Mixing Bowl"]),
  ("rice-noodles-with-spicy-pork-and-herbs", ["Stockpot", "Saucepan", "Whisk", "Wooden Spoon", "Meat Mallet"]),
  ("cauliflower-chaat-for-one", ["Food Processor", "Skillet"]),
  ("pepper-steak-and-celery-stir-fry-with-lemon", ["Cast Iron Skillet", "Skillet", "Tongs", "Chef's Knife", "Box Grater", "Mixing Bowl", "Peeler"]),
  ("ginger-dill-salmon", ["Sheet Pan", "Cutting Board", "Box Grater", "Thermometer", "Mixing Bowl", "Meat Mallet", "Parchment Paper"]),
  ("keema-spiced-ground-meat", ["Food Processor", "Skillet"]),
  ("quinoa-and-broccoli-spoon-salad", ["Saucepan", "Whisk", "Box Grater", "Mixing Bowl", "Zester"]),
  ("roasted-broccoli-and-whipped-tofu-with-chile-crisp-crunch", ["Sheet Pan", "Blender", "Food Processor", "Skillet", "Aluminum Foil"]),
  ("grilled-steak-with-sauce-rof", ["Grill", "Food Processor", "Mixing Bowl", "Zester"]),
  ("mojo-chicken-with-pineapple", ["Sheet Pan", "Cutting Board", "Mixing Bowl", "Zester", "Aluminum Foil"]),
  ("sabzi-polo-herbed-rice-with-tahdig", ["Cast Iron Skillet", "Skillet", "Stockpot", "Wooden Spoon", "Spatula", "Colander", "Cutting Board", "Mixing Bowl"]),
  ("salad-e-shirazi-persian-cucumber-tomato-and-onion-salad", ["Whisk", "Mixing Bowl"]),
  ("spiced-chicken-and-rice-with-cardamom-and-cinnamon", ["Dutch Oven", "Skillet"]),
  ("shrimp-fried-rice", ["Cast Iron Skillet", "Skillet", "Spider/Skimmer"]),
  ("spicy-tuna-salad-with-crispy-rice", ["Skillet", "Mixing Bowl"]),
  ("spicy-turkey-stir-fry-with-crisp-garlic-and-ginger", ["Skillet", "Spider/Skimmer"]),
  ("ginger-scallion-chicken-and-rice", ["Dutch Oven", "Wok", "Skillet", "Tongs"]),
  ("soy-sauce-noodles-with-cabbage-and-fried-eggs", ["Cast Iron Skillet", "Wok", "Skillet", "Stockpot"]),
  ("broccoli-rabe-pesto-pasta", ["Blender", "Food Processor", "Stockpot", "Tongs", "Box Grater", "Spider/Skimmer"]),
  ("sheet-pan-quesadillas", ["Sheet Pan", "Spatula"]),
  ("crispy-gnocchi-with-spinach-and-feta", ["Cast Iron Skillet", "Skillet", "Mixing Bowl"]),
  ("creamy-asparagus-pasta-with-peas-and-mint", ["Skillet", "Stockpot", "Colander", "Box Grater", "Zester"]),
  ("lemony-orzo-with-asparagus-and-garlic-bread-crumbs", ["Saucepan", "Box Grater", "Mixing Bowl", "Zester"]),
  ("collard-greens", ["Dutch Oven", "Cutting Board"]),
  ("smothered-chicken", ["Skillet"]),
  ("bbq-pepper-shrimp", ["Skillet", "Wooden Spoon", "Spider/Skimmer"]),
  ("lazy-daisy-cake", ["Stand Mixer", "Saucepan", "Baking Dish", "Whisk", "Wire Rack", "Parchment Paper"]),
  ("cauliflower-shawarma-with-spicy-tahini", ["Sheet Pan", "Baking Dish", "Whisk", "Box Grater", "Mixing Bowl"]),
  ("miso-butter-chicken-with-grapefruit", ["Baking Dish", "Whisk", "Cutting Board", "Box Grater", "Zester"]),
  ("stir-fried-cabbage-and-pork-in-fish-sauce-butter", ["Skillet"]),
  ("sausage-and-barley-soup-with-greens", ["Dutch Oven", "Box Grater"]),
  ("ramen-with-charred-scallions-green-beans-and-chile-oil", ["Wok", "Skillet", "Stockpot", "Saucepan"]),
  ("chicken-biryani", ["Dutch Oven", "Skillet", "Box Grater", "Mixing Bowl", "Spider/Skimmer"]),
  ("salpicon-de-pescado-spicy-citrus-marinated-fish", ["Sheet Pan", "Whisk", "Box Grater", "Pastry Brush", "Mixing Bowl", "Parchment Paper"]),
  ("jjajangmyeon-black-bean-noodles", ["Dutch Oven", "Skillet", "Stockpot", "Tongs", "Ladle", "Colander", "Box Grater", "Peeler", "Meat Mallet"]),
  ("chicken-jalfrezi", ["Skillet", "Box Grater"]),
  ("mongolian-beef", ["Cast Iron Skillet", "Wok", "Skillet", "Whisk", "Wooden Spoon", "Spatula", "Chef's Knife", "Mixing Bowl"]),
  ("rice-noodles-with-egg-drop-gravy", ["Cast Iron Skillet", "Skillet", "Stockpot", "Tongs", "Mixing Bowl"]),
  ("roast-tarragon-cognac-chicken", ["Sheet Pan", "Skillet", "Baking Dish", "Pastry Brush", "Mixing Bowl"]),
  ("honey-soy-braised-pork-with-lime-and-ginger", ["Dutch Oven", "Whisk", "Tongs", "Ladle", "Box Grater", "Zester"]),
  ("smashed-beef-kebab-with-cucumber-yogurt-1", ["Cast Iron Skillet", "Skillet", "Wooden Spoon", "Box Grater", "Mixing Bowl"]),
  ("chicken-cobbler", ["Food Processor", "Skillet", "Whisk", "Mixing Bowl"]),
  ("five-spice-roasted-carrots-with-toasted-almonds", ["Sheet Pan", "Box Grater", "Mixing Bowl"]),
  ("cod-celery-and-potato-stew-with-coconut-and-herbs", ["Sheet Pan", "Stockpot", "Wire Rack"]),
  ("chicken-and-chickpea-tray-bake", ["Sheet Pan", "Tongs"]),
  ("asian-sesame-seared-or-grilled-tuna-gluten-free", ["Cast Iron Skillet", "Skillet", "Whisk", "Box Grater"]),
  ("cabbage-with-spiced-rum-butter-and-scallions", ["Dutch Oven", "Box Grater"]),
  ("herby-skillet-chicken-with-greens", ["Skillet", "Box Grater", "Mixing Bowl", "Zester"]),
  ("fresh-spring-rolls", ["Stockpot", "Cutting Board", "Box Grater", "Mixing Bowl", "Spider/Skimmer", "Meat Mallet"]),
  ("hoisin-peanut-shrimp-and-slaw", ["Sheet Pan", "Box Grater", "Mixing Bowl", "Zester", "Aluminum Foil"]),
  ("smashed-beef-kebab-with-cucumber-yogurt", ["Cast Iron Skillet", "Skillet", "Wooden Spoon", "Box Grater", "Mixing Bowl"]),
  ("kimchi-napjak-mandu-flat-dumplings", ["Sheet Pan", "Skillet", "Stockpot", "Tongs", "Colander", "Mixing Bowl", "Spider/Skimmer", "Parchment Paper"]),
  ("chile-oil-wontons", ["Sheet Pan", "Stockpot", "Saucepan", "Spatula", "Mixing Bowl", "Spider/Skimmer", "Plastic Wrap"]),
  ("nasi-biryani", ["Dutch Oven", "Skillet", "Spatula", "Box Grater", "Mixing Bowl"]),
  ("singaporean-chicken-curry", ["Dutch Oven", "Wok", "Mixing Bowl"]),
  ("chicken-lo-mein", ["Skillet", "Stockpot", "Whisk", "Tongs", "Colander", "Mixing Bowl"]),
  ("garlic-braised-chicken", ["Dutch Oven"]),
  ("chicken-and-red-lentil-soup-with-lemony-yogurt", ["Stockpot", "Tongs", "Ladle", "Mixing Bowl"]),
  ("mexican-7-layer-dip", ["Baking Dish"]),
  ("award-winning-healthy-turkey-instant-pot-chili", ["Instant Pot", "Slow Cooker"]),
  ("one-pot-beans-greens-and-grains", ["Dutch Oven", "Stockpot", "Box Grater", "Mixing Bowl", "Zester"]),
  ("pozole-verde", ["Sheet Pan", "Food Processor", "Stockpot", "Tongs", "Ladle"]),
  ("plantains-with-jammy-tomatoes-and-eggs", ["Skillet", "Spatula", "Chef's Knife", "Meat Mallet", "Aluminum Foil"]),
  ("malaay-qumbe-coconut-fish-curry", ["Stockpot"]),
  ("egg-salad", ["Wooden Spoon", "Mixing Bowl"]),
  ("kimchi-and-potato-hash-with-eggs", ["Skillet"]),
  ("orange-beef", ["Wok", "Skillet", "Zester"]),
  ("easy-chimichangas", ["Sheet Pan", "Cast Iron Skillet", "Skillet", "Box Grater", "Pastry Brush", "Thermometer", "Mixing Bowl"]),
  ("mississippi-roast", ["Slow Cooker", "Skillet", "Whisk", "Cutting Board", "Mixing Bowl"]),
  ("marsala-chicken-meatballs", ["Sheet Pan", "Skillet", "Wooden Spoon", "Mixing Bowl", "Meat Mallet"]),
  ("vegetable-pajeon-korean-scallion-pancakes-with-vegetables", ["Skillet", "Whisk", "Box Grater", "Mixing Bowl"]),
  ("apple-galette", ["Sheet Pan", "Rolling Pin", "Pastry Brush", "Mixing Bowl", "Spider/Skimmer", "Parchment Paper"]),
  ("eli-zabars-egg-salad-sandwich", ["Mixing Bowl"]),
  ("one-pot-chicken-and-lentils", ["Dutch Oven", "Box Grater"]),
  ("charred-cabbage-with-miso-browned-butter", ["Cast Iron Skillet", "Skillet", "Tongs"]),
  ("gochujang-shrimp-pasta", ["Skillet", "Stockpot", "Colander", "Mixing Bowl", "Spider/Skimmer"]),
  ("skillet-chicken-with-black-beans-rice-and-chiles", ["Skillet", "Saucepan", "Box Grater"]),
  ("baked-tamarind-fish", ["Baking Dish", "Whisk", "Spatula", "Aluminum Foil"]),
  ("buffalo-cauliflower", ["Sheet Pan", "Skillet", "Saucepan", "Box Grater", "Mixing Bowl", "Spider/Skimmer"]),
  ("baked-apple-cider-doughnuts", ["Stand Mixer", "Whisk", "Box Grater", "Pastry Brush", "Mixing Bowl"]),
  ("chile-crisp-shrimp-and-green-beans", ["Skillet", "Mixing Bowl"]),
  ("farro-with-salmon-cucumber-radicchio-and-dill", ["Skillet", "Mixing Bowl", "Zester"]),
  ("crispy-rice-with-dill-and-runny-eggs", ["Sheet Pan", "Skillet", "Aluminum Foil"]),
  ("spicy-soy-braised-short-ribs", ["Slow Cooker", "Stockpot"]),
  ("sweet-and-sour-cauliflower", ["Air Fryer", "Sheet Pan", "Saucepan", "Whisk", "Mixing Bowl"]),
  ("lemony-shrimp-and-bean-stew", ["Stockpot", "Box Grater", "Mixing Bowl", "Zester", "Spider/Skimmer"]),
  ("one-pot-chicken-and-rice-with-ginger", ["Dutch Oven", "Box Grater"]),
  ("holiday-gingerbread-cake-with-molasses-whipped-cream", ["Stand Mixer", "Baking Dish", "Whisk", "Mixing Bowl"]),
  ("caramelized-kimchi-baked-potatoes", ["Sheet Pan", "Skillet"]),
  ("chinese-smashed-cucumbers-with-sesame-oil-and-garlic", ["Colander", "Mixing Bowl", "Meat Mallet"]),
  ("roasted-cauliflower-salad-with-halloumi-and-lemon", ["Sheet Pan", "Cast Iron Skillet", "Skillet", "Mixing Bowl", "Meat Mallet"]),
  ("kale-sauce-pasta", ["Blender", "Skillet", "Stockpot", "Tongs", "Ladle", "Colander", "Box Grater"]),
  ("pork-meatballs-with-ginger-and-fish-sauce", ["Sheet Pan", "Mixing Bowl"]),
  ("pasta-with-andouille-sausage-beans-and-greens", ["Skillet", "Stockpot", "Colander", "Box Grater", "Zester", "Meat Mallet"]),
  ("instant-pot-herb-garlic-roast-chicken-with-potatoes-duo-crisp-classic", ["Instant Pot", "Air Fryer", "Saucepan", "Steamer", "Whisk", "Wooden Spoon", "Pastry Brush"]),
  ("air-fryer-curly-zucchini-fries", ["Air Fryer", "Whisk", "Mixing Bowl"]),
  ("air-fryer-apple-chips-recipe", ["Air Fryer", "Chef's Knife", "Mandoline", "Mixing Bowl"]),
  ("air-fryer-kale-chips", ["Instant Pot", "Air Fryer", "Salad Spinner"]),
  ("instant-pot-air-fryer-chicken-wings", ["Instant Pot", "Air Fryer", "Sheet Pan", "Whisk", "Tongs", "Mixing Bowl", "Aluminum Foil"]),
  ("citrus-salmon-recipe", ["Sheet Pan", "Pastry Brush"]),
  ("skillet-ginger-chicken-with-apricots-1", ["Skillet", "Wooden Spoon", "Spatula", "Tongs", "Box Grater", "Mixing Bowl"]),
  ("best-black-bean-soup", ["Blender", "Immersion Blender", "Food Processor"]),
  ("mie-goreng", ["Cast Iron Skillet", "Wok", "Skillet", "Spatula", "Meat Mallet"]),
  ("miso-leeks-with-white-beans", ["Dutch Oven", "Skillet", "Saucepan", "Whisk", "Ladle", "Colander", "Box Grater", "Mixing Bowl", "Spider/Skimmer"]),
  ("sheet-pan-harissa-salmon-with-potatoes-and-citrus", ["Sheet Pan", "Whisk", "Box Grater", "Mixing Bowl", "Zester", "Parchment Paper"]),
  ("smashed-cucumber-avocado-and-shrimp-salad", ["Skillet", "Whisk", "Colander", "Rolling Pin", "Mixing Bowl", "Spider/Skimmer"]),
  ("one-pot-turmeric-coconut-rice-with-greens", ["Dutch Oven", "Saucepan", "Spatula", "Mixing Bowl", "Zester"]),
  ("red-cabbage-salad-with-orange-vinaigrette", ["Whisk", "Mixing Bowl", "Zester"]),
  ("sour-cream-pound-cake", ["Sheet Pan", "Stand Mixer", "Bundt Pan", "Whisk", "Spatula", "Mixing Bowl", "Wire Rack"]),
  ("nam-prik-ong-lasagna", ["Stockpot", "Baking Dish", "Mixing Bowl", "Meat Mallet"]),
  ("saag-paneer-lasagna", ["Blender", "Stockpot", "Baking Dish", "Whisk", "Wooden Spoon", "Colander", "Box Grater", "Aluminum Foil"]),
  ("crispy-shrimp-cakes-with-chile-lime-mayo", ["Sheet Pan", "Blender", "Food Processor", "Skillet", "Whisk", "Mixing Bowl", "Zester"]),
  ("lemony-pasta-with-braised-white-beans", ["Dutch Oven", "Skillet", "Stockpot", "Colander", "Box Grater", "Mixing Bowl", "Zester"]),
  ("momofukus-bo-ssam", ["Baking Dish", "Pastry Brush", "Mixing Bowl", "Plastic Wrap"]),
  ("caramelized-brussels-sprouts-pasta-with-toasted-chickpeas", ["Dutch Oven", "Skillet", "Colander", "Box Grater"]),
  ("cagaar-spinach-stew-1", ["Saucepan"]),
  ("spicy-slow-roasted-salmon-with-cucumbers-and-feta", ["Skillet", "Thermometer"]),
  ("skillet-chicken-with-couscous-lemon-and-halloumi", ["Skillet", "Cutting Board", "Chef's Knife", "Mixing Bowl", "Zester", "Aluminum Foil"]),
  ("lemony-chicken-feta-meatball-soup-with-spinach", ["Dutch Oven", "Box Grater", "Mixing Bowl"]),
  ("beef-tenderloin", ["Skillet", "Cutting Board", "Pastry Brush", "Thermometer", "Mixing Bowl", "Aluminum Foil"]),
  ("tomato-and-mozzarella-bites", ["Whisk", "Mixing Bowl"]),
  ("shrimp-curry-potstickers", ["Sheet Pan", "Skillet", "Stockpot", "Box Grater", "Spider/Skimmer", "Parchment Paper"]),
  ("lauren-conrad-s-brie-apple-tart", ["Sheet Pan"]),
  ("whipped-ricotta-three-ways", ["Stand Mixer", "Skillet", "Baking Dish", "Whisk", "Mixing Bowl", "Zester"]),
  ("ranch-croquettes", ["Skillet", "Box Grater", "Mixing Bowl"]),
  ("beef-empanadas", ["Sheet Pan", "Skillet", "Pastry Brush", "Parchment Paper"]),
  ("cranberry-baked-brie", ["Cast Iron Skillet", "Skillet", "Saucepan", "Zester"]),
  ("gingery-shrimp-toasts", ["Food Processor", "Pastry Brush", "Mixing Bowl", "Aluminum Foil"]),
  ("parthian-chicken", ["Pastry Brush"]),
  ("instant-pot-shipwreck-stew", ["Instant Pot"]),
  ("instant-pot-korean-beef-tacos", ["Instant Pot"]),
  ("chili-garlic-instant-pot-noodles", ["Instant Pot"]),
  ("instant-pot-short-rib-ragu", ["Instant Pot", "Sheet Pan", "Tongs"]),
  ("instant-pot-pasta-with-meatballs", ["Instant Pot", "Box Grater", "Zester"]),
  ("instant-pot-buffalo-chicken-tacos", ["Instant Pot", "Sheet Pan", "Food Processor"]),
  ("everything-greek-pork-pitas", ["Instant Pot", "Slow Cooker"]),
  ("instant-pot-hawaiian-chicken-tacos-with-jalapeno-ranch-slaw", ["Instant Pot", "Sheet Pan", "Food Processor"]),
  ("the-best-chicken-tinga-tacos", ["Blender", "Skillet"]),
  ("instant-pot-spicy-short-rib-noodle-soup", ["Instant Pot"]),
  ("instant-pot-turkey-bean-soup", ["Instant Pot", "Pressure Cooker", "Blender", "Immersion Blender", "Ladle"]),
  ("easy-braised-chicken-drumsticks-in-tomatillo-sauce-instant-pot-slow-cooker-or-stove-top", ["Instant Pot", "Slow Cooker"]),
  ("honey-teriyaki-drumsticks", ["Instant Pot", "Skillet", "Box Grater"]),
  ("pressure-cooker-stewed-chicken-with-corn-pollo-guisado-con-maiz", ["Instant Pot", "Pressure Cooker"]),
  ("navy-bean-bacon-and-spinach-soup-pressure-cooker-slow-cooker-or-stove-top", ["Instant Pot", "Pressure Cooker", "Slow Cooker", "Blender", "Skillet", "Stockpot", "Ladle"]),
  ("unstuffed-cabbage-bowls", ["Instant Pot", "Dutch Oven", "Stockpot"]),
  ("instant-pot-chicken-tikka-masala-with-cauliflower-and-peas", ["Instant Pot", "Blender", "Box Grater"]),
  ("instant-pot-turkey-meatball-and-ditalini-soup", ["Instant Pot", "Box Grater", "Mixing Bowl"]),
  ("moroccan-meatballs", ["Instant Pot", "Slow Cooker", "Mixing Bowl"]),
  ("seattle-smoked-salmon-chowder", ["Instant Pot", "Dutch Oven", "Blender", "Ladle"]),
  ("red-lentil-soup", ["Instant Pot", "Dutch Oven", "Stockpot"]),
  ("instant-pot-corned-beef-and-cabbage-1", ["Instant Pot"]),
  ("chicken-dal-curry", ["Instant Pot"]),
  ("dominican-beans", ["Instant Pot", "Pressure Cooker", "Blender", "Skillet"]),
  ("instant-pot-bolognese", ["Instant Pot", "Wooden Spoon"]),
  ("ropa-vieja-instant-pot-or-dutch-oven", ["Instant Pot", "Pressure Cooker", "Slow Cooker", "Dutch Oven", "Whisk", "Mixing Bowl", "Meat Mallet"]),
  ("buffalo-chicken-lettuce-wraps-slow-cooker-instant-pot", ["Instant Pot", "Slow Cooker"]),
  ("salisbury-steak-meatballs-instant-pot-stove-top-slow-cooker", ["Instant Pot", "Slow Cooker", "Skillet", "Mixing Bowl"]),
  ("instant-pot-lobster-tails", ["Instant Pot", "Kitchen Shears"]),
  ("instant-pot-chicken-fajitas-1", ["Instant Pot", "Tongs", "Mixing Bowl"]),
  ("instant-pot-sausage-and-kale-pasta", ["Instant Pot"]),
  ("pressure-cooker-wild-boar-ragu-ragu-di-cinghiale", ["Pressure Cooker"]),
  ("pressure-cooker-cochinita-pibil-yucatecan-pit-cooked-pork", ["Instant Pot", "Pressure Cooker", "Saucepan", "Mixing Bowl"]),
  ("pressure-cooker-lamb-shanks", ["Instant Pot", "Pressure Cooker"]),
  ("pressure-cooker-pork-and-cider-stew", ["Instant Pot", "Pressure Cooker", "Steamer", "Tongs", "Spider/Skimmer"]),
  ("pressure-cooker-beef-carbonnade", ["Instant Pot", "Pressure Cooker", "Wooden Spoon", "Meat Mallet"]),
  ("pressure-cooker-beer-braised-flank-steak-tacos", ["Instant Pot", "Pressure Cooker", "Wooden Spoon", "Colander", "Spider/Skimmer"]),
  ("pressure-cooker-italian-sunday-gravy", ["Instant Pot", "Pressure Cooker", "Wooden Spoon", "Ladle", "Mixing Bowl"]),
  ("pressure-cooker-shredded-chicken-in-black-mole-sauce", ["Instant Pot", "Pressure Cooker", "Wooden Spoon", "Spider/Skimmer"]),
  ("instant-pot-jerk-ribs", ["Instant Pot", "Pressure Cooker", "Sheet Pan", "Food Processor", "Baking Dish", "Plastic Wrap"]),
  ("instant-pot-lamb-youvetsi-greek-lamb-stew-with-orzo", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-chickpea-and-chorizo-tacos", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-black-eyed-peas-and-collard-greens", ["Instant Pot", "Pressure Cooker", "Colander"]),
  ("instant-pot-chicken-paprikash-recipe-with-boneless-chicken-thighs", ["Instant Pot", "Pressure Cooker", "Whisk", "Wooden Spoon", "Mixing Bowl", "Meat Mallet"]),
  ("pressure-cooker-chinese-red-cooked-chicken-thighs", ["Instant Pot", "Pressure Cooker", "Whisk", "Ladle", "Mixing Bowl", "Spider/Skimmer"]),
  ("pressure-cooker-chicken-tacos-tinga-de-pollo", ["Instant Pot", "Pressure Cooker", "Ladle", "Spider/Skimmer"]),
  ("instant-pot-beef-and-black-eyed-pea-stew", ["Instant Pot", "Pressure Cooker", "Wooden Spoon", "Ladle", "Colander"]),
  ("instant-pot-pepper-steak-recipe", ["Instant Pot", "Pressure Cooker", "Whisk", "Mixing Bowl", "Meat Mallet"]),
  ("instant-pot-chicken-drumsticks-with-potatoes", ["Instant Pot", "Pressure Cooker", "Wooden Spoon", "Tongs", "Ladle", "Spider/Skimmer"]),
  ("pressure-cooker-cannellini-beans-with-bacon-swiss-chard-and-pasta", ["Instant Pot", "Pressure Cooker", "Colander", "Mixing Bowl", "Zester"]),
  ("instant-pot-meatball-soup-recipe", ["Instant Pot", "Pressure Cooker", "Wooden Spoon", "Ladle", "Box Grater", "Mixing Bowl"]),
  ("instant-pot-prik-king-pork-curry", ["Instant Pot", "Pressure Cooker", "Ladle"]),
  ("instant-pot-beef-stew-with-spanish-smoked-paprika", ["Instant Pot", "Pressure Cooker", "Whisk"]),
  ("instant-pot-beef-brisket-recipe", ["Instant Pot", "Pressure Cooker", "Meat Mallet"]),
  ("instant-pot-apple-ribs", ["Instant Pot", "Pressure Cooker", "Sheet Pan", "Whisk", "Pastry Brush", "Mixing Bowl"]),
  ("instant-pot-flank-steak-recipe", ["Instant Pot", "Pressure Cooker", "Ladle", "Spider/Skimmer"]),
  ("pressure-cooker-texas-red-chili-recipe", ["Instant Pot", "Pressure Cooker", "Whisk", "Wooden Spoon", "Ladle", "Spider/Skimmer"]),
  ("instant-pot-thai-yellow-curry-recipe", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-sloppy-top-round-sandwiches-with-certified-angus-beef-r", ["Instant Pot", "Pressure Cooker", "Ladle", "Spider/Skimmer"]),
  ("pressure-cooker-beef-brisket-enchiladas-with-red-chile-sauce", ["Instant Pot", "Pressure Cooker", "Blender", "Baking Dish", "Tongs", "Colander", "Spider/Skimmer", "Kitchen Shears"]),
  ("instant-pot-barbecue-beef-sandwich-recipe", ["Instant Pot", "Pressure Cooker", "Whisk", "Ladle", "Mixing Bowl", "Spider/Skimmer"]),
  ("instant-pot-goat-curry-recipe", ["Instant Pot", "Pressure Cooker", "Wooden Spoon"]),
  ("instant-pot-chinese-pork-meatballs-lions-head-meatballs", ["Instant Pot", "Pressure Cooker", "Mixing Bowl", "Spider/Skimmer", "Meat Mallet"]),
  ("instant-pot-lemon-pepper-wings", ["Instant Pot", "Pressure Cooker", "Sheet Pan", "Whisk", "Mixing Bowl"]),
  ("instant-pot-chicken-wings-recipe", ["Instant Pot", "Pressure Cooker", "Sheet Pan", "Whisk", "Tongs", "Mixing Bowl"]),
  ("instant-pot-brown-rice-jambalaya", ["Instant Pot", "Pressure Cooker", "Wooden Spoon"]),
  ("pressure-cooker-lentil-sausage-soup", ["Instant Pot", "Pressure Cooker", "Colander", "Spider/Skimmer"]),
  ("instant-pot-meatball-recipe", ["Instant Pot", "Pressure Cooker", "Box Grater", "Mixing Bowl", "Spider/Skimmer"]),
  ("instant-pot-cajun-pinto-beans", ["Instant Pot", "Pressure Cooker", "Blender", "Immersion Blender", "Ladle", "Colander", "Meat Mallet"]),
  ("instant-pot-rustic-rotisserie-chicken-potato-leek-soup", ["Instant Pot", "Pressure Cooker", "Wooden Spoon", "Ladle", "Colander", "Spider/Skimmer", "Meat Mallet"]),
  ("instant-pot-day-after-thanksgiving-turkey-soup-with-mashed-potato-dumplings", ["Instant Pot", "Pressure Cooker", "Colander", "Mixing Bowl", "Spider/Skimmer"]),
  ("instant-pot-venison-chili", ["Instant Pot", "Pressure Cooker", "Wooden Spoon"]),
  ("instant-pot-15-bean-soup-recipe", ["Instant Pot", "Pressure Cooker", "Spider/Skimmer"]),
  ("pressure-cooker-umbrian-lentils-and-sausage", ["Instant Pot", "Pressure Cooker", "Colander", "Spider/Skimmer"]),
  ("instant-pot-beef-short-rib-tacos-with-dried-chile-pepper-sauce", ["Instant Pot", "Pressure Cooker", "Blender", "Tongs", "Colander", "Spider/Skimmer", "Kitchen Shears"]),
  ("instant-pot-birria-tacos-recipe", ["Instant Pot", "Pressure Cooker", "Blender", "Ladle", "Spider/Skimmer"]),
  ("instant-pot-easy-braised-oxtail", ["Instant Pot", "Pressure Cooker", "Tongs", "Colander", "Spider/Skimmer"]),
  ("instant-pot-thai-panang-curry-with-beef", ["Instant Pot", "Pressure Cooker", "Ladle", "Meat Mallet"]),
  ("pressure-cooker-korean-bbq-pork-lettuce-wraps", ["Instant Pot", "Pressure Cooker", "Spider/Skimmer", "Meat Mallet"]),
  ("instant-pot-provencal-beef-stew-recipe", ["Instant Pot", "Pressure Cooker", "Whisk"]),
  ("instant-pot-turkey-thighs-with-thanksgiving-flavors", ["Instant Pot", "Pressure Cooker", "Whisk", "Wooden Spoon", "Tongs", "Ladle", "Mixing Bowl", "Spider/Skimmer"]),
  ("instant-pot-collard-greens-with-bacon", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-chili-mac-recipe", ["Instant Pot", "Pressure Cooker", "Wooden Spoon", "Colander"]),
  ("instant-pot-stuffed-bell-peppers-recipe", ["Instant Pot", "Pressure Cooker", "Mixing Bowl"]),
  ("instant-pot-miso-ramen", ["Instant Pot", "Pressure Cooker", "Whisk", "Ladle", "Colander", "Mixing Bowl", "Spider/Skimmer"]),
  ("pressure-cooker-italian-meat-sauce", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-beef-and-barley-soup", ["Instant Pot", "Pressure Cooker", "Baking Dish", "Spider/Skimmer"]),
  ("instant-pot-chinese-beef-noodle-soup-with-short-ribs", ["Instant Pot", "Pressure Cooker", "Ladle"]),
  ("instant-pot-japanese-curry-recipe", ["Instant Pot", "Pressure Cooker", "Ladle", "Box Grater"]),
  ("instant-pot-chashu-pork-shoulder-japanese-braised-pork", ["Instant Pot", "Pressure Cooker", "Slow Cooker", "Skillet", "Ladle"]),
  ("instant-pot-japanese-egg-salad-sandwich-tamago-sando", ["Instant Pot", "Pressure Cooker", "Steamer", "Mixing Bowl"]),
  ("pressure-cooker-asian-zing-chicken-wings-from-frozen", ["Instant Pot", "Pressure Cooker", "Sheet Pan", "Whisk", "Tongs", "Mixing Bowl", "Spider/Skimmer"]),
  ("instant-pot-jamaican-beef-stew", ["Instant Pot", "Pressure Cooker", "Whisk"]),
  ("instant-pot-white-turkey-chili-recipe-with-dried-white-beans", ["Instant Pot", "Pressure Cooker", "Sheet Pan", "Wooden Spoon", "Ladle"]),
  ("pressure-cooker-7-hour-leg-of-lamb-in-90-minutes", ["Instant Pot", "Pressure Cooker", "Spatula", "Tongs", "Meat Mallet"]),
  ("instant-pot-carne-guisada-tacos", ["Instant Pot", "Pressure Cooker", "Whisk", "Wooden Spoon"]),
  ("instant-pot-thai-shrimp-curry-with-red-curry-paste", ["Instant Pot", "Pressure Cooker", "Ladle"]),
  ("instant-pot-ham", ["Instant Pot", "Cutting Board", "Chef's Knife", "Thermometer", "Mixing Bowl"]),
  ("instant-pot-shredded-chicken", ["Instant Pot", "Thermometer", "Mixing Bowl"]),
  ("instant-pot-pinto-beans", ["Instant Pot", "Wooden Spoon"]),
  ("instant-pot-chicken-noodle-soup", ["Instant Pot", "Wooden Spoon", "Mixing Bowl"]),
  ("instant-pot-meatloaf", ["Instant Pot", "Pressure Cooker", "Skillet", "Box Grater", "Thermometer", "Mixing Bowl", "Aluminum Foil"]),
  ("instant-pot-chicken-wings", ["Instant Pot", "Pressure Cooker", "Steamer", "Mixing Bowl", "Wire Rack"]),
  ("instant-pot-chicken-and-dumplings", ["Instant Pot", "Whisk", "Mixing Bowl", "Meat Mallet"]),
  ("instant-pot-beef-stroganoff", ["Instant Pot", "Pressure Cooker", "Saucepan", "Wooden Spoon", "Cutting Board", "Mixing Bowl"]),
  ("instant-pot-bbq-chicken", ["Instant Pot", "Pressure Cooker", "Steamer"]),
  ("instant-pot-country-style-ribs", ["Instant Pot", "Air Fryer"]),
  ("instant-pot-chicken-and-rice", ["Instant Pot", "Wooden Spoon"]),
  ("instant-pot-corned-beef-and-cabbage", ["Instant Pot", "Pressure Cooker", "Cutting Board"]),
  ("instant-pot-butter-chicken-1", ["Instant Pot", "Blender", "Immersion Blender"]),
  ("instant-pot-salsa-chicken", ["Instant Pot", "Air Fryer"]),
  ("instant-pot-brisket", ["Instant Pot", "Cutting Board", "Pastry Brush", "Mixing Bowl"]),
  ("instant-pot-pho", ["Instant Pot", "Wooden Spoon", "Ladle", "Colander", "Mixing Bowl", "Meat Mallet"]),
  ("instant-pot-pulled-pork-2-0", ["Instant Pot", "Wooden Spoon", "Pastry Brush"]),
  ("instant-pot-mac-and-cheese-1", ["Instant Pot", "Spatula", "Box Grater", "Mixing Bowl"]),
  ("instant-pot-beef-stew-1", ["Instant Pot", "Wooden Spoon"]),
  ("instant-pot-roast-beef", ["Instant Pot", "Wooden Spoon", "Cutting Board", "Thermometer", "Aluminum Foil"]),
  ("instant-pot-ribs-1", ["Instant Pot", "Air Fryer", "Cutting Board", "Pastry Brush"]),
  ("instant-pot-chili", ["Instant Pot", "Wooden Spoon", "Mixing Bowl"]),
  ("instant-pot-pot-roast", ["Instant Pot", "Wooden Spoon", "Aluminum Foil"]),
  ("seared-shrimp-with-chard-chiles-and-ginger", ["Skillet", "Box Grater"]),
  ("pumpkin-peanut-rice-balls-with-maafe", ["Stockpot", "Saucepan", "Wooden Spoon", "Aluminum Foil"]),
  ("ssamjang-pork-meatballs", ["Sheet Pan", "Mixing Bowl", "Aluminum Foil"]),
  ("craig-claibornes-smothered-chicken", ["Cast Iron Skillet", "Skillet", "Whisk"]),
  ("meskouta-moroccan-orange-cake", ["Stand Mixer", "Whisk", "Spatula", "Mixing Bowl", "Zester", "Peeler", "Wire Rack", "Parchment Paper"]),
  ("vegan-dan-dan-noodles-with-eggplant", ["Wok", "Skillet", "Stockpot", "Whisk", "Box Grater", "Meat Mallet"]),
  ("instant-pot-sausage-pasta-recipe", ["Instant Pot", "Box Grater"]),
  ("vegetable-yakisoba", ["Skillet", "Colander", "Box Grater", "Mixing Bowl"]),
  ("one-pot-chicken-and-rice-with-caramelized-lemon", ["Dutch Oven"]),
  ("sausage-and-peppers", ["Skillet"]),
  ("braised-white-beans-and-greens-with-parmesan", ["Dutch Oven", "Skillet", "Wooden Spoon", "Box Grater"]),
  ("bistec-a-la-yucateca-tacos-yucatan-steak-tacos", ["Cast Iron Skillet", "Blender", "Skillet", "Mixing Bowl"]),
  ("fish-tacos-recipe-with-best-fish-taco-sauce", ["Sheet Pan", "Skillet", "Whisk", "Box Grater", "Mixing Bowl"]),
  ("nasi-goreng-ayam-indonesian-chicken-fried-rice", ["Wok", "Skillet", "Wooden Spoon", "Mixing Bowl"]),
  ("oyakodon-chicken-and-egg-rice-bowl", ["Skillet", "Tongs", "Mixing Bowl"]),
  ("panang-curry", ["Skillet", "Mortar and Pestle", "Wooden Spoon", "Box Grater", "Mixing Bowl", "Zester", "Meat Mallet"]),
  ("prosciutto-and-melon-salad", ["Box Grater", "Mixing Bowl", "Zester"]),
  ("lemon-bundt-cake", ["Stand Mixer", "Bundt Pan", "Whisk", "Spatula", "Pastry Brush", "Mixing Bowl", "Zester"]),
  ("yakitori-style-salmon-with-scallions-and-zucchini", ["Cast Iron Skillet", "Grill", "Saucepan", "Whisk", "Mixing Bowl"]),
  ("peach-cucumber-and-mozzarella-salad-with-gochujang-vinaigrette", ["Whisk", "Box Grater", "Mixing Bowl"]),
  ("lazi-ji-chongqing-chicken-with-chiles", ["Wok", "Skillet", "Rolling Pin", "Pastry Brush", "Spider/Skimmer"]),
  ("instant-pot-korean-short-ribs", ["Instant Pot", "Food Processor", "Stockpot", "Mixing Bowl", "Spider/Skimmer"]),
  ("mango-slaw", ["Tongs", "Mixing Bowl"]),
  ("dumpling-and-smashed-cucumber-salad-with-peanut-sauce", ["Cast Iron Skillet", "Skillet", "Whisk", "Colander", "Cutting Board", "Chef's Knife", "Rolling Pin", "Mixing Bowl"]),
  ("one-pot-mushroom-and-ginger-rice", ["Dutch Oven"]),
  ("bill-blasss-meatloaf", ["Skillet", "Whisk", "Wooden Spoon", "Mixing Bowl"]),
  ("grilled-lemongrass-pork-1", ["Grill", "Blender", "Food Processor", "Saucepan", "Box Grater", "Mandoline", "Pastry Brush", "Mixing Bowl", "Meat Mallet"]),
  ("chan-chan-yaki-miso-butter-salmon", ["Skillet", "Mixing Bowl"]),
  ("smashed-cucumber-and-chicken-salad", ["Whisk", "Colander", "Cutting Board", "Chef's Knife", "Mixing Bowl"]),
  ("west-indian-kedgeree-coconut-curry-rice-with-cod", ["Skillet", "Saucepan"]),
  ("grilled-shrimp-with-spicy-slaw", ["Grill", "Whisk", "Mixing Bowl"]),
  ("sticky-miso-salmon-bowl-1", ["Sheet Pan", "Saucepan", "Whisk", "Spatula", "Tongs", "Box Grater", "Mixing Bowl", "Zester", "Aluminum Foil"]),
  ("fresh-tomato-basil-and-prosciutto-pasta", ["Skillet", "Stockpot", "Tongs", "Colander"]),
  ("pork-bulgogi-with-spring-vegetables", ["Skillet", "Whisk", "Box Grater", "Mixing Bowl"]),
  ("cold-noodles-with-zucchini", ["Skillet", "Cutting Board", "Mixing Bowl"]),
  ("fall-off-the-bone-instant-pot-ribs", ["Instant Pot", "Pressure Cooker", "Sheet Pan", "Aluminum Foil"]),
  ("smacked-cucumber-quick-kimchi", ["Whisk", "Colander", "Cutting Board", "Chef's Knife", "Box Grater", "Mixing Bowl", "Meat Mallet"]),
  ("citrusy-couscous-salad-with-broccoli-and-feta", ["Whisk"]),
  ("sticky-miso-salmon-bowl", ["Sheet Pan", "Saucepan", "Whisk", "Spatula", "Tongs", "Box Grater", "Mixing Bowl", "Zester", "Aluminum Foil"]),
  ("bok-choy-instant-pot-recipe", ["Instant Pot"]),
  ("tajin-grilled-chicken", ["Grill", "Whisk", "Box Grater", "Pastry Brush", "Mixing Bowl", "Zester"]),
  ("one-pot-ratatouille-pasta-1", ["Dutch Oven", "Box Grater"]),
  ("creamy-coconut-lime-rice-with-peanuts", ["Whisk", "Box Grater", "Zester"]),
  ("roasted-salmon-with-miso-rice-and-ginger-scallion-vinaigrette", ["Sheet Pan", "Saucepan", "Whisk", "Mixing Bowl"]),
  ("spicy-cumin-lamb-burgers", ["Wok", "Skillet", "Whisk", "Rolling Pin", "Mixing Bowl", "Plastic Wrap"]),
  ("hara-masala-murgh-green-masala-chicken", ["Wok", "Saucepan", "Box Grater"]),
  ("chicken-and-rice-with-scallion-ginger-sauce", ["Saucepan", "Box Grater", "Mixing Bowl"]),
  ("honey-garlic-chicken", ["Skillet", "Tongs", "Box Grater"]),
  ("one-pot-ratatouille-pasta", ["Dutch Oven", "Box Grater"]),
  ("garlicky-chicken-sandwiches-with-red-cabbage-slaw", ["Skillet", "Whisk", "Box Grater", "Mixing Bowl", "Aluminum Foil"]),
  ("tuna-mayo-rice-bowl", ["Mixing Bowl"]),
  ("joojeh-kabab-ba-holu-saffron-chicken-kababs-with-peaches", ["Grill", "Skillet", "Saucepan", "Mortar and Pestle", "Wooden Spoon", "Box Grater", "Mixing Bowl", "Zester"]),
  ("instant-pot-eastern-carolina-bbq-pulled-pork", ["Instant Pot"]),
  ("watermelon-salad-with-feta-mint", ["Whisk", "Mixing Bowl"]),
  ("one-pot-spaghetti-with-cherry-tomatoes-and-kale", ["Tongs", "Zester"]),
  ("charred-bok-choy-and-cannellini-bean-salad", ["Skillet", "Whisk", "Box Grater", "Mixing Bowl"]),
  ("cold-noodle-salad-with-spicy-peanut-sauce", ["Whisk", "Box Grater", "Mixing Bowl"]),
  ("scotcheroos", ["Stockpot", "Baking Dish", "Spatula", "Cutting Board", "Thermometer", "Parchment Paper"]),
  ("pan-seared-asparagus-with-cashews-1", ["Skillet"]),
  ("one-pan-pork-chops-with-feta-snap-peas-and-mint", ["Skillet"]),
  ("sheet-pan-roasted-salmon-with-pea-pesto", ["Sheet Pan", "Food Processor", "Saucepan", "Parchment Paper"]),
  ("meatloaf", ["Sheet Pan", "Skillet", "Whisk", "Thermometer", "Mixing Bowl"]),
  ("pearl-couscous-with-creamy-feta-and-chickpeas-1", ["Baking Dish", "Box Grater", "Zester", "Aluminum Foil"]),
  ("lemon-bars", ["Whisk", "Box Grater", "Mixing Bowl", "Zester"]),
  ("chile-roasted-chicken-with-honey-lemon-and-feta", ["Sheet Pan", "Tongs", "Box Grater", "Thermometer", "Mixing Bowl", "Parchment Paper"]),
  ("salted-margarita-bars", ["Food Processor", "Baking Dish", "Whisk", "Cutting Board", "Rolling Pin", "Mixing Bowl", "Zester", "Parchment Paper"]),
  ("easy-grilled-chicken-poke-bowls", ["Grill", "Saucepan", "Spatula", "Colander", "Box Grater", "Mixing Bowl"]),
  ("sticky-gochujang-chicken", ["Grill", "Skillet", "Box Grater", "Mandoline", "Mixing Bowl"]),
  ("salmon-crudo-with-soy-lime-dressing", ["Whisk", "Chef's Knife", "Box Grater", "Mixing Bowl", "Zester"]),
  ("bang-bang-salmon-bowls", ["Saucepan", "Whisk", "Mixing Bowl"]),
  ("speedy-smash-dumpling-tacos", ["Skillet", "Box Grater", "Mixing Bowl"]),
  ("smash-banh-mi-tacos", ["Skillet", "Spatula", "Box Grater", "Mixing Bowl"]),
  ("pan-roasted-fish-fillets-with-herb-butter", ["Cast Iron Skillet", "Skillet", "Spatula", "Pastry Brush"]),
  ("chicken-galbi-noodle-salad", ["Skillet", "Stockpot", "Colander", "Mixing Bowl"]),
  ("sweet-tea-brined-roast-chicken", ["Sheet Pan", "Stockpot", "Whisk", "Aluminum Foil"]),
  ("no-bake-mango-lime-cheesecake", ["Slow Cooker", "Food Processor", "Stand Mixer", "Whisk", "Spatula", "Mixing Bowl", "Zester", "Parchment Paper", "Plastic Wrap"]),
  ("slow-cooker-chicken-ragu-with-herbed-ricotta", ["Slow Cooker", "Stockpot", "Colander", "Mixing Bowl"]),
  ("glazed-lamb-meatballs-with-golden-raisins-and-pine-nuts", ["Skillet", "Whisk", "Mixing Bowl"]),
  ("gingery-meatballs-in-tomato-sauce", ["Skillet", "Box Grater", "Mixing Bowl"]),
  ("chicken-katsu", ["Cast Iron Skillet", "Skillet", "Box Grater", "Thermometer", "Mixing Bowl"]),
  ("spaghetti-al-limone-with-shrimp", ["Skillet", "Stockpot", "Colander", "Box Grater", "Zester"]),
  ("pan-seared-asparagus-with-cashews", ["Skillet"]),
  ("spring-chicken-with-mushroom-and-lemon", ["Dutch Oven", "Skillet", "Colander", "Zester"]),
  ("creamy-white-beans-with-herb-oil", ["Food Processor", "Skillet", "Spatula", "Mixing Bowl"]),
  ("grilled-lemongrass-pork", ["Grill", "Blender", "Food Processor", "Saucepan", "Box Grater", "Mandoline", "Pastry Brush", "Mixing Bowl", "Meat Mallet"]),
  ("spicy-sesame-noodles-with-chicken-and-peanuts", ["Skillet", "Stockpot", "Wooden Spoon"]),
  ("irish-tacos", ["Sheet Pan", "Whisk", "Mixing Bowl", "Aluminum Foil"]),
  ("sticky-coconut-chicken-and-rice", ["Dutch Oven"]),
  ("sheet-pan-chicken-with-potatoes-arugula-and-garlic-yogurt", ["Sheet Pan", "Whisk", "Box Grater", "Mixing Bowl", "Zester"]),
  ("curry-udon", ["Stockpot", "Saucepan", "Whisk", "Tongs"]),
  ("crisp-gnocchi-with-sausage-and-peas", ["Cast Iron Skillet", "Skillet", "Box Grater"]),
  ("roasted-chicken-thighs-with-hot-honey-and-lime", ["Sheet Pan", "Whisk", "Pastry Brush", "Zester", "Aluminum Foil"]),
  ("one-pan-creamy-artichokes-and-peas", ["Skillet", "Box Grater", "Zester"]),
  ("shrimp-piccata-spaghetti", ["Skillet", "Stockpot", "Colander"]),
  ("harissa-honey-pork-tenderloin", ["Skillet", "Cutting Board", "Thermometer", "Mixing Bowl"]),
  ("baked-tomato-pasta-with-harissa-and-halloumi", ["Stockpot", "Baking Dish", "Colander", "Box Grater"]),
  ("gochujang-buttered-noodles", ["Skillet", "Stockpot", "Spatula", "Colander"]),
  ("pasta-with-spicy-sausage-broccoli-rabe-and-chickpeas", ["Dutch Oven", "Skillet", "Stockpot", "Wooden Spoon", "Colander", "Box Grater", "Zester", "Spider/Skimmer"]),
  ("skillet-ginger-chicken-with-apricots", ["Skillet", "Wooden Spoon", "Spatula", "Tongs", "Box Grater", "Mixing Bowl"]),
  ("pearl-couscous-with-creamy-feta-and-chickpeas", ["Baking Dish", "Box Grater", "Zester", "Aluminum Foil"]),
  ("taverna-salad", ["Skillet", "Whisk", "Cutting Board", "Mixing Bowl"]),
  ("slow-cooker-honey-soy-braised-pork-with-lime-and-ginger", ["Slow Cooker", "Stockpot", "Whisk", "Tongs", "Ladle", "Box Grater", "Zester"]),
  ("turmeric-black-pepper-chicken-with-asparagus", ["Skillet", "Mixing Bowl"]),
  ("cagaar-spinach-stew", ["Saucepan"]),
  ("lemony-pasta-with-asparagus-and-white-beans", ["Skillet", "Stockpot", "Colander", "Box Grater", "Mixing Bowl", "Zester"]),
  ("one-pot-braised-chicken-with-coconut-milk-tomato-and-ginger", ["Skillet"]),
  ("aloo-chicken", ["Box Grater"]),
  ("instant-pot-chicken-fajitas", ["Instant Pot", "Pressure Cooker"]),
  ("slow-cooked-red-wine-beef-stew", ["Skillet", "Mixing Bowl", "Peeler"]),
  ("lablabi-tunisian-chickpea-soup", ["Slow Cooker", "Sheet Pan", "Dutch Oven", "Blender", "Immersion Blender", "Food Processor", "Skillet", "Stockpot", "Ladle", "Box Grater", "Zester", "Spider/Skimmer"]),
  ("moroccan-steamed-lamb-shoulder", ["Pressure Cooker", "Slow Cooker", "Blender", "Food Processor", "Steamer", "Ladle", "Mixing Bowl"]),
  ("baek-kimchi-jjigae-white-kimchi-stew", ["Dutch Oven", "Stockpot"]),
  ("pressure-cooker-vietnamese-caramel-pork-and-eggs", ["Instant Pot", "Pressure Cooker", "Saucepan", "Tongs", "Colander"]),
  ("pressure-cooker-chicken-tagine-with-butternut-squash", ["Instant Pot", "Pressure Cooker", "Meat Mallet"]),
  ("pressure-cooker-corned-beef-and-cabbage", ["Instant Pot", "Pressure Cooker", "Sheet Pan", "Tongs", "Cutting Board", "Mixing Bowl", "Meat Mallet", "Aluminum Foil"]),
  ("pressure-cooker-chicken-korma", ["Instant Pot", "Pressure Cooker", "Saucepan", "Box Grater", "Mixing Bowl", "Spider/Skimmer"]),
  ("salmon-with-potatoes-and-horseradish-tarragon-sauce", ["Baking Dish", "Pastry Brush", "Mixing Bowl"]),
  ("instant-pot-chicken-lettuce-wraps", ["Instant Pot", "Spatula"]),
  ("instant-pot-chicken-tagine", ["Instant Pot", "Cutting Board", "Box Grater"]),
  ("white-bean-chicken-chili", ["Dutch Oven", "Blender", "Immersion Blender"]),
  ("honey-balsamic-instant-pot-chicken", ["Instant Pot", "Pressure Cooker", "Skillet", "Mixing Bowl"]),
  ("pressure-cooker-coconut-curry-chicken", ["Instant Pot", "Pressure Cooker", "Box Grater", "Microplane", "Spider/Skimmer"]),
  ("pressure-cooker-korean-soy-glazed-pork-belly", ["Instant Pot", "Pressure Cooker", "Mixing Bowl"]),
  ("pressure-cooker-indian-butter-shrimp", ["Instant Pot", "Pressure Cooker", "Box Grater", "Microplane", "Mixing Bowl", "Zester"]),
  ("pressure-cooker-white-bean-parmesan-soup", ["Instant Pot", "Pressure Cooker", "Box Grater", "Meat Mallet"]),
  ("pressure-cooker-vietnamese-caramel-salmon", ["Instant Pot", "Pressure Cooker", "Whisk", "Box Grater", "Zester"]),
  ("instant-pot-carrot-saffron-risotto", ["Instant Pot", "Pressure Cooker", "Box Grater"]),
  ("pressure-cooker-salsa-verde-chicken", ["Instant Pot", "Pressure Cooker", "Spider/Skimmer"]),
  ("instant-pot-dakdori-tang", ["Instant Pot", "Pressure Cooker", "Spatula", "Tongs"]),
  ("pressure-cooker-shrimp-biryani", ["Instant Pot", "Pressure Cooker", "Wooden Spoon"]),
  ("irish-cream-coffee-cake", ["Stand Mixer", "Baking Dish", "Whisk", "Spatula", "Mixing Bowl", "Parchment Paper"]),
  ("maple-baked-salmon", ["Baking Dish", "Mixing Bowl"]),
  ("jocon-chicken-and-tomatillo-stew", ["Sheet Pan", "Blender", "Immersion Blender", "Skillet", "Stockpot", "Mixing Bowl"]),
  ("marry-me-chicken", ["Sheet Pan", "Box Grater"]),
  ("instant-pot-minestrone-soup-1", ["Instant Pot", "Dutch Oven", "Box Grater"]),
  ("slow-cooker-sweet-and-sour-chicken", ["Instant Pot", "Slow Cooker", "Skillet", "Whisk", "Mixing Bowl"]),
  ("slow-cooker-kung-pao-chicken-instant-pot-meal-prep-video", ["Instant Pot", "Slow Cooker", "Skillet", "Whisk", "Box Grater", "Mixing Bowl"]),
  ("instant-pot-beef-and-broccoli", ["Instant Pot", "Whisk", "Box Grater", "Mixing Bowl"]),
  ("instant-pot-cashew-chicken", ["Instant Pot", "Whisk", "Mixing Bowl"]),
  ("irish-beef-stew", ["Instant Pot", "Pressure Cooker", "Whisk"]),
  ("pasta-e-fagioli-soup", ["Instant Pot", "Dutch Oven", "Colander", "Meat Mallet"]),
  ("egg-roll-in-a-bowl", ["Wok", "Skillet", "Whisk", "Box Grater", "Mixing Bowl"]),
  ("best-southern-hoecakes", ["Skillet", "Whisk", "Mixing Bowl"]),
  ("instant-pot-black-eyed-peas-with-collard-greens", ["Instant Pot", "Tongs"]),
  ("instant-pot-green-beans-and-potatoes", ["Instant Pot"]),
  ("instant-pot-creamy-bacon-pasta", ["Instant Pot", "Box Grater"]),
  ("instant-pot-chicken-bacon-ranch-pasta", ["Instant Pot", "Pressure Cooker", "Colander"]),
  ("instant-pot-zuppa-toscana-olive-garden-copycat", ["Instant Pot", "Wooden Spoon", "Box Grater"]),
  ("hot-buttered-cider-with-rum", ["Stockpot", "Whisk", "Ladle", "Mixing Bowl"]),
  ("ultimate-grasshopper-cookies", ["Parchment Paper"]),
  ("vegetarian-black-bean-chili", ["Dutch Oven", "Box Grater"]),
  ("vegetable-biryani-tehri", ["Instant Pot", "Pressure Cooker"]),
  ("vegan-african-peanut-stew-in-the-instant-pot-r", ["Instant Pot", "Pressure Cooker"]),
  ("valerio-s-pulled-pork-sandwich", ["Pressure Cooker", "Saucepan"]),
  ("the-instant-pot-5-5-5-method-will-change-your-life", ["Instant Pot"]),
  ("the-best-instant-pot-r-soup-i-ve-ever-made", ["Instant Pot", "Pressure Cooker"]),
  ("sweet-tea-old-fashioned", ["Zester"]),
  ("sweet-and-spicy-asian-pork-tenderloin-in-the-instant-pot-r", ["Instant Pot", "Pressure Cooker", "Cutting Board", "Box Grater", "Mixing Bowl", "Aluminum Foil"]),
  ("sushi-bundt-cake-nadia-aidi", ["Bundt Pan", "Rice Cooker"]),
  ("smoky-tomato-white-bean-soup", ["Instant Pot"]),
  ("slow-cooker-pork-shoulder", ["Slow Cooker", "Food Processor", "Saucepan", "Whisk"]),
  ("slow-cooker-louisiana-ribs", ["Slow Cooker", "Whisk", "Mixing Bowl"]),
  ("slow-cooker-chicken-thighs", ["Slow Cooker", "Skillet", "Whisk", "Mixing Bowl"]),
  ("slow-cooker-beef-broccoli", ["Slow Cooker", "Whisk"]),
  ("slow-cooked-cashew-chicken", ["Pressure Cooker", "Skillet", "Box Grater"]),
  ("scalloped-potatoes", ["Saucepan"]),
  ("sausage-broccoli-pasta", ["Cast Iron Skillet", "Skillet", "Stockpot", "Wooden Spoon", "Colander", "Box Grater"]),
  ("rice-meatballs", ["Instant Pot", "Pressure Cooker"]),
  ("reverse-seared-instant-pot-prime-rib-and-gravy", ["Instant Pot", "Whisk", "Colander", "Cutting Board", "Thermometer", "Mixing Bowl"]),
  ("pressure-cooker-thai-sweet-chili-pork-bowls", ["Instant Pot", "Pressure Cooker", "Whisk"]),
  ("pressure-cooker-thai-coconut-beef", ["Instant Pot", "Pressure Cooker", "Whisk"]),
  ("pressure-cooker-teriyaki-chicken", ["Instant Pot", "Pressure Cooker", "Whisk", "Spider/Skimmer", "Aluminum Foil"]),
  ("pressure-cooker-spicy-pork-and-squash-ragu", ["Instant Pot", "Pressure Cooker"]),
  ("pressure-cooker-smoked-salmon-pasta", ["Instant Pot", "Pressure Cooker"]),
  ("pressure-cooker-sauerbraten", ["Instant Pot", "Pressure Cooker", "Mixing Bowl"]),
  ("pressure-cooker-rigatoni-with-sausage-peas", ["Instant Pot", "Pressure Cooker"]),
  ("pressure-cooker-ramen-recipe", ["Instant Pot", "Pressure Cooker", "Stockpot", "Tongs", "Colander"]),
  ("pressure-cooker-pot-roast-hash", ["Instant Pot", "Pressure Cooker", "Skillet", "Whisk", "Spider/Skimmer"]),
  ("pressure-cooker-pork-and-apple-curry", ["Instant Pot", "Pressure Cooker", "Thermometer", "Mixing Bowl"]),
  ("pressure-cooker-orange-chipotle-chicken", ["Instant Pot", "Pressure Cooker", "Blender", "Box Grater", "Thermometer", "Mixing Bowl", "Zester"]),
  ("pressure-cooker-lentil-stew", ["Instant Pot", "Pressure Cooker", "Skillet"]),
  ("pressure-cooker-kale-greens", ["Instant Pot", "Pressure Cooker"]),
  ("pressure-cooker-italian-turkey-breast", ["Instant Pot", "Pressure Cooker", "Pastry Brush", "Thermometer"]),
  ("pressure-cooker-italian-sausage-kale-soup", ["Instant Pot", "Pressure Cooker", "Box Grater"]),
  ("pressure-cooker-italian-chicken-soup", ["Instant Pot", "Pressure Cooker"]),
  ("pressure-cooker-hoisin-meatballs", ["Instant Pot", "Pressure Cooker", "Whisk", "Mixing Bowl"]),
  ("pressure-cooker-hearty-pork-black-bean-nachos", ["Instant Pot", "Pressure Cooker", "Food Processor"]),
  ("pressure-cooker-ham-cheddar-breakfast-casserole", ["Instant Pot", "Pressure Cooker", "Baking Dish", "Whisk", "Aluminum Foil"]),
  ("pressure-cooker-german-goulash", ["Instant Pot", "Pressure Cooker"]),
  ("pressure-cooker-garlic-dill-deviled-eggs", ["Instant Pot", "Pressure Cooker"]),
  ("pressure-cooker-curried-chicken-meatball-wraps", ["Instant Pot", "Pressure Cooker", "Mixing Bowl"]),
  ("pressure-cooker-cuban-pulled-pork-sandwiches", ["Instant Pot", "Pressure Cooker"]),
  ("pressure-cooker-chicken-bog", ["Instant Pot", "Pressure Cooker"]),
  ("pressure-cooker-cheddar-bacon-ale-dip", ["Instant Pot", "Pressure Cooker"]),
  ("pressure-cooker-butter-beans-with-beer-and-bacon", ["Instant Pot", "Pressure Cooker"]),
  ("pressure-cooker-black-eyed-peas-with-ham", ["Instant Pot", "Pressure Cooker", "Spider/Skimmer"]),
  ("pressure-cooker-black-beans", ["Instant Pot", "Pressure Cooker"]),
  ("pressure-cooker-beer-braised-pulled-ham", ["Instant Pot", "Pressure Cooker", "Whisk"]),
  ("pressure-cooker-beef-osso-bucco", ["Instant Pot", "Pressure Cooker", "Box Grater", "Mixing Bowl", "Zester"]),
  ("pressure-cooker-beef-brisket-in-beer", ["Instant Pot", "Pressure Cooker", "Mixing Bowl", "Aluminum Foil"]),
  ("pressure-cooker-barbeque-chicken", ["Instant Pot", "Pressure Cooker"]),
  ("pressure-cooker-barbecued-beef-ribs", ["Instant Pot", "Pressure Cooker", "Saucepan"]),
  ("pressure-cooker-autumn-apple-chicken", ["Instant Pot", "Pressure Cooker", "Thermometer"]),
  ("pressure-cooker-apple-balsamic-chicken", ["Instant Pot", "Pressure Cooker", "Saucepan", "Whisk", "Mixing Bowl"]),
  ("new-mexico-green-chile-brisket-stew", ["Instant Pot", "Pressure Cooker"]),
  ("makhani-daal-buttery-lentils", ["Instant Pot", "Pressure Cooker", "Skillet"]),
  ("korean-beef-bulgogi-recipe-in-the-instant-pot", ["Instant Pot", "Box Grater"]),
  ("jamaican-oxtail-with-broad-beans", ["Pressure Cooker", "Skillet"]),
  ("instant-pot-zuppa-toscana-sausage-potato-soup", ["Instant Pot"]),
  ("instant-pot-wings", ["Instant Pot", "Sheet Pan", "Whisk", "Mixing Bowl", "Aluminum Foil"]),
  ("instant-pot-whole-chicken", ["Instant Pot", "Pressure Cooker", "Pastry Brush", "Mixing Bowl"]),
  ("instant-pot-whiskey-and-honey-glazed-ham", ["Instant Pot", "Sheet Pan", "Whisk", "Pastry Brush", "Mixing Bowl", "Aluminum Foil"]),
  ("instant-pot-thai-red-lentil-soup", ["Instant Pot"]),
  ("instant-pot-thai-chicken-curry", ["Instant Pot"]),
  ("instant-pot-tex-mex-beef-stew", ["Instant Pot", "Wooden Spoon", "Mixing Bowl"]),
  ("instant-pot-taco-pasta", ["Instant Pot", "Colander"]),
  ("instant-pot-swedish-meatballs", ["Instant Pot", "Sheet Pan", "Whisk", "Box Grater", "Mixing Bowl"]),
  ("instant-pot-split-pea-soup", ["Instant Pot"]),
  ("instant-pot-spaghetti", ["Instant Pot", "Spatula", "Colander"]),
  ("instant-pot-soy-ginger-salmon", ["Instant Pot", "Wooden Spoon", "Spatula", "Box Grater", "Zester"]),
  ("instant-pot-soto-ayam", ["Instant Pot", "Food Processor", "Tongs", "Thermometer", "Mixing Bowl", "Peeler", "Spider/Skimmer", "Meat Mallet"]),
  ("instant-pot-short-ribs-with-roasted-seaweed-gremolata", ["Instant Pot", "Skillet", "Box Grater"]),
  ("instant-pot-short-ribs-with-red-wine", ["Instant Pot", "Whisk", "Spatula", "Mixing Bowl"]),
  ("instant-pot-short-ribs", ["Instant Pot", "Wooden Spoon"]),
  ("instant-pot-sesame-chicken", ["Instant Pot", "Pressure Cooker", "Whisk", "Mixing Bowl"]),
  ("instant-pot-salisbury-steak-meatballs-with-video", ["Instant Pot", "Whisk", "Spatula", "Mixing Bowl"]),
  ("instant-pot-rice", ["Instant Pot", "Colander"]),
  ("instant-pot-ribs", ["Instant Pot", "Sheet Pan", "Mixing Bowl", "Aluminum Foil"]),
  ("instant-pot-r-yardbird-chili-with-white-beans", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-r-yankee-pot-roast", ["Instant Pot", "Pressure Cooker", "Wooden Spoon", "Mixing Bowl", "Aluminum Foil"]),
  ("instant-pot-r-white-bean-soup-with-prosciutto", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-r-vegan-red-beans-and-rice", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-r-tuscan-chicken-pasta", ["Instant Pot", "Pressure Cooker", "Wooden Spoon"]),
  ("instant-pot-r-turkey-chili", ["Instant Pot", "Pressure Cooker", "Mixing Bowl"]),
  ("instant-pot-r-traditional-dressing", ["Instant Pot", "Pressure Cooker", "Baking Dish", "Mixing Bowl"]),
  ("instant-pot-r-thai-style-green-curry-chicken", ["Instant Pot", "Pressure Cooker", "Whisk", "Wooden Spoon", "Box Grater", "Zester", "Meat Mallet"]),
  ("instant-pot-r-tamales", ["Instant Pot", "Pressure Cooker", "Dutch Oven", "Blender", "Stand Mixer", "Saucepan", "Baking Dish", "Steamer", "Colander"]),
  ("instant-pot-r-swedish-meatballs", ["Instant Pot", "Pressure Cooker", "Whisk", "Wooden Spoon", "Mixing Bowl", "Aluminum Foil"]),
  ("instant-pot-r-spicy-beef-curry-stew", ["Instant Pot", "Pressure Cooker", "Wooden Spoon"]),
  ("instant-pot-r-spanish-chicken-and-rice", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-r-southern-style-green-beans-from-a-can", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-r-salisbury-steak-with-onion-and-mushroom-gravy", ["Instant Pot", "Pressure Cooker", "Mixing Bowl", "Plastic Wrap"]),
  ("instant-pot-r-red-thai-curry-chicken", ["Instant Pot", "Pressure Cooker", "Meat Mallet"]),
  ("instant-pot-r-provencal-honey-lemon-chicken", ["Instant Pot", "Pressure Cooker", "Sheet Pan", "Saucepan", "Whisk", "Pastry Brush", "Mixing Bowl", "Zester", "Aluminum Foil"]),
  ("instant-pot-r-protein-packed-vegetarian-chili", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-r-pork-tenderloin", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-r-pork-adobo", ["Instant Pot", "Pressure Cooker", "Mixing Bowl"]),
  ("instant-pot-r-moroccan-chicken", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-r-mongolian-beef", ["Instant Pot", "Pressure Cooker", "Whisk", "Pastry Brush", "Aluminum Foil"]),
  ("instant-pot-r-mexican-quinoa", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-r-mexican-chicken-and-rice-bowls", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-r-meatloaf", ["Instant Pot", "Pressure Cooker", "Sheet Pan", "Pastry Brush", "Mixing Bowl", "Aluminum Foil"]),
  ("instant-pot-r-lime-cilantro-rice", ["Instant Pot", "Pressure Cooker", "Zester"]),
  ("instant-pot-r-lentil-vegetable-soup", ["Instant Pot", "Pressure Cooker", "Zester"]),
  ("instant-pot-r-lentil-and-ham-soup", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-r-lemon-garlic-chicken", ["Instant Pot", "Pressure Cooker", "Wooden Spoon", "Mixing Bowl", "Zester"]),
  ("instant-pot-r-lebanese-lentil-soup-shorbat-adas", ["Instant Pot", "Pressure Cooker", "Sheet Pan", "Blender", "Immersion Blender"]),
  ("instant-pot-r-lamb-tagine-with-lentils", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-r-keto-chicken-and-kale-stew", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-r-indian-chicken-curry", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-r-honey-sriracha-glazed-ham", ["Instant Pot", "Pressure Cooker", "Whisk"]),
  ("instant-pot-r-honey-mustard-salmon-from-frozen", ["Instant Pot", "Pressure Cooker", "Sheet Pan", "Mixing Bowl", "Parchment Paper"]),
  ("instant-pot-r-honey-garlic-chicken", ["Instant Pot", "Pressure Cooker", "Wooden Spoon", "Mixing Bowl"]),
  ("instant-pot-r-herbed-israeli-couscous", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-r-hawaii-style-shoyu-chicken-drumsticks", ["Instant Pot", "Pressure Cooker", "Mixing Bowl"]),
  ("instant-pot-r-guinness-r-corned-beef", ["Instant Pot", "Pressure Cooker", "Sheet Pan", "Aluminum Foil"]),
  ("instant-pot-r-ground-beef-stroganoff", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-r-green-chili-chicken-and-rice", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-r-general-tso-s-chicken", ["Instant Pot", "Pressure Cooker", "Whisk"]),
  ("instant-pot-r-galbi-korean-style-short-ribs", ["Instant Pot", "Pressure Cooker", "Blender", "Food Processor", "Mixing Bowl"]),
  ("instant-pot-r-egg-roll-in-a-bowl", ["Instant Pot", "Pressure Cooker", "Box Grater"]),
  ("instant-pot-r-dijon-pork-chops", ["Instant Pot", "Pressure Cooker", "Mixing Bowl"]),
  ("instant-pot-r-crusty-no-knead-bread", ["Instant Pot", "Pressure Cooker", "Sheet Pan", "Dutch Oven", "Whisk", "Mixing Bowl", "Wire Rack", "Parchment Paper"]),
  ("instant-pot-r-creamy-chicken-stew", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-r-collard-greens", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-r-chilorio", ["Instant Pot", "Pressure Cooker", "Blender"]),
  ("instant-pot-r-chile-verde", ["Instant Pot", "Pressure Cooker", "Food Processor", "Wooden Spoon"]),
  ("instant-pot-r-chicken-risotto", ["Instant Pot", "Pressure Cooker", "Wooden Spoon", "Box Grater", "Mixing Bowl"]),
  ("instant-pot-r-chicken-posole-verde", ["Instant Pot", "Pressure Cooker", "Blender", "Ladle"]),
  ("instant-pot-r-chicken-enchiladas", ["Instant Pot", "Pressure Cooker", "Skillet", "Baking Dish", "Cutting Board", "Mixing Bowl"]),
  ("instant-pot-r-chicken-biryani", ["Instant Pot", "Pressure Cooker", "Colander", "Box Grater", "Mixing Bowl"]),
  ("instant-pot-r-chicken-and-gravy", ["Instant Pot", "Pressure Cooker", "Whisk", "Mixing Bowl", "Aluminum Foil"]),
  ("instant-pot-r-chicken-and-farro-soup", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-r-caldillo", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-r-cajun-jambalaya", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-r-buckwheat-minestra", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-r-brisket-barbacoa-with-poblano-peppers-and-onions", ["Instant Pot", "Pressure Cooker", "Blender", "Skillet", "Wooden Spoon", "Tongs"]),
  ("instant-pot-r-beef-tips", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-r-beef-and-mushroom-stew", ["Instant Pot", "Pressure Cooker", "Wooden Spoon", "Tongs", "Mixing Bowl"]),
  ("instant-pot-r-beef-and-barley-soup", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-r-bang-bang-shrimp-pasta", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-pumpkin-walnut-chili", ["Instant Pot"]),
  ("instant-pot-puerto-rican-pernil", ["Instant Pot", "Pressure Cooker", "Food Processor"]),
  ("instant-pot-pozole-rojo", ["Instant Pot", "Sheet Pan", "Blender"]),
  ("instant-pot-pot-roast-recipe", ["Instant Pot", "Whisk", "Tongs", "Colander", "Mixing Bowl"]),
  ("instant-pot-pot-roast-potatoes", ["Instant Pot", "Whisk"]),
  ("instant-pot-pork-tenderloin", ["Instant Pot"]),
  ("instant-pot-pork-loin", ["Instant Pot", "Whisk", "Cutting Board", "Thermometer", "Mixing Bowl"]),
  ("instant-pot-pork-lettuce-wraps", ["Instant Pot", "Wooden Spoon", "Colander"]),
  ("instant-pot-pork-chops-with-honey-garlic-sauce", ["Instant Pot", "Thermometer", "Mixing Bowl"]),
  ("instant-pot-pasta-with-sausage", ["Instant Pot"]),
  ("instant-pot-orange-chicken", ["Instant Pot", "Whisk", "Mixing Bowl", "Zester"]),
  ("instant-pot-or-not-soy-ginger-pork-with-noodles-and-greens", ["Instant Pot", "Pressure Cooker", "Stockpot", "Saucepan", "Spider/Skimmer", "Aluminum Foil"]),
  ("instant-pot-moroccan-lamb-stew-with-potatoes", ["Instant Pot", "Zester"]),
  ("instant-pot-minestrone-soup", ["Instant Pot", "Colander", "Box Grater"]),
  ("instant-pot-meatballs-with-marinara-sauce", ["Instant Pot", "Box Grater", "Thermometer", "Mixing Bowl"]),
  ("instant-pot-mashed-potatoes", ["Instant Pot", "Saucepan", "Mixing Bowl"]),
  ("instant-pot-mac-and-cheese", ["Instant Pot"]),
  ("instant-pot-lentil-soup", ["Instant Pot", "Box Grater"]),
  ("instant-pot-lemon-frozen-chicken-with-orzo", ["Instant Pot", "Tongs", "Cutting Board", "Box Grater", "Zester"]),
  ("instant-pot-lemon-chicken-with-garlic", ["Instant Pot", "Cast Iron Skillet", "Skillet", "Tongs", "Zester"]),
  ("instant-pot-lamb-shanks", ["Instant Pot", "Whisk", "Colander", "Mixing Bowl"]),
  ("instant-pot-korean-beef", ["Instant Pot", "Whisk", "Box Grater", "Mixing Bowl"]),
  ("instant-pot-ground-turkey-potato-stew", ["Instant Pot", "Spatula"]),
  ("instant-pot-goulash", ["Instant Pot", "Colander"]),
  ("instant-pot-fall-off-the-bone-chicken", ["Instant Pot", "Whisk", "Tongs", "Mixing Bowl"]),
  ("instant-pot-crispy-carnitas-with-chipotle-peach-salsa", ["Instant Pot", "Slow Cooker", "Sheet Pan", "Blender", "Box Grater"]),
  ("instant-pot-creamy-basil-chicken-and-tortellini", ["Instant Pot", "Cutting Board", "Box Grater"]),
  ("instant-pot-cola-braised-short-ribs", ["Instant Pot", "Whisk", "Wooden Spoon", "Ladle", "Mixing Bowl"]),
  ("instant-pot-clam-chowder", ["Instant Pot", "Pressure Cooker"]),
  ("instant-pot-chicken-with-rice-and-peas", ["Instant Pot", "Box Grater", "Zester"]),
  ("instant-pot-chicken-tortilla-soup", ["Instant Pot"]),
  ("instant-pot-chicken-rice", ["Instant Pot"]),
  ("instant-pot-chicken-cacciatore", ["Instant Pot", "Spider/Skimmer", "Meat Mallet"]),
  ("instant-pot-chicken-and-broccoli-teriyaki-dump-dinner", ["Instant Pot"]),
  ("instant-pot-chicken-alfredo", ["Instant Pot", "Box Grater"]),
  ("instant-pot-cauliflower-tikka-masala", ["Instant Pot", "Saucepan", "Box Grater"]),
  ("instant-pot-carnitas", ["Instant Pot", "Mixing Bowl", "Spider/Skimmer"]),
  ("instant-pot-butter-chicken", ["Instant Pot", "Box Grater"]),
  ("instant-pot-brussels-sprouts", ["Instant Pot", "Pressure Cooker", "Spider/Skimmer"]),
  ("instant-pot-beef-stew", ["Instant Pot", "Mixing Bowl"]),
  ("instant-pot-beef-chili", ["Instant Pot"]),
  ("instant-pot-beef-bourguignon", ["Instant Pot"]),
  ("instant-pot-beef-barley-soup", ["Instant Pot"]),
  ("instant-pot-bang-bang-pasta", ["Instant Pot"]),
  ("instant-pot-balsamic-pork-tenderloin", ["Instant Pot", "Pressure Cooker", "Whisk", "Tongs", "Cutting Board"]),
  ("indian-goat-curry", ["Instant Pot", "Pressure Cooker"]),
  ("honey-garlic-instant-pot-pork-tenderloin", ["Instant Pot", "Spatula", "Cutting Board", "Mixing Bowl"]),
  ("honey-garlic-instant-pot-chicken-breasts", ["Instant Pot", "Cutting Board", "Thermometer", "Mixing Bowl"]),
  ("healthier-instant-pot-coq-au-vin", ["Instant Pot", "Slow Cooker", "Skillet", "Box Grater"]),
  ("finnish-salmon-soup-lohikeitto", ["Saucepan"]),
  ("easy-instant-pot-r-green-moong-dal", ["Instant Pot", "Pressure Cooker"]),
  ("easy-instant-pot-r-chicken-tikka-masala", ["Instant Pot", "Pressure Cooker"]),
  ("crock-pot-spaghetti", ["Slow Cooker", "Box Grater", "Mixing Bowl"]),
  ("crock-pot-chicken-fajitas", ["Slow Cooker", "Spider/Skimmer"]),
  ("crock-pot-chicken-drumsticks", ["Slow Cooker", "Sheet Pan", "Whisk", "Mixing Bowl", "Aluminum Foil"]),
  ("crock-pot-chicken-and-dumplings", ["Slow Cooker"]),
  ("creamy-instant-pot-chicken-noodles", ["Instant Pot"]),
  ("ciabatta-stuffing-with-chestnuts-and-pancetta", ["Skillet", "Baking Dish", "Box Grater", "Mixing Bowl", "Spider/Skimmer", "Aluminum Foil"]),
  ("chana-masala-instant-pot-or-stovetop", ["Instant Pot", "Slow Cooker"]),
  ("cava-cucumber-mint-lime-recipe", ["Blender"]),
  ("cameron-s-ground-turkey-salsa-ranchera-for-tacos-and-burritos", ["Instant Pot", "Pressure Cooker"]),
  ("butternut-squash-risotto", ["Instant Pot", "Wooden Spoon"]),
  ("boneless-turkey-breast-in-the-instant-pot-r", ["Instant Pot", "Pressure Cooker", "Whisk", "Wooden Spoon", "Cutting Board", "Thermometer", "Mixing Bowl", "Aluminum Foil"]),
  ("authentic-bangladeshi-beef-curry", ["Skillet"]),
  ("asian-pot-roast-in-an-instant-pot-r", ["Instant Pot", "Pressure Cooker", "Whisk"]),]

# ─────────────────────────────────────────────
# STEP 1: TAGS & CATEGORIES
# ─────────────────────────────────────────────

def get_or_create_organizer(name, cache, endpoint):
    if name in cache: return cache[name]
    r = api_post(endpoint, {"name": name})
    if r and "id" in r:
        entry = {"id": r["id"], "name": name, "slug": r.get("slug", name_to_slug(name))}
        cache[name] = entry
        return entry
    # Search fallback
    results = api_get(f"{endpoint}?perPage=500")
    for item in results.get("items", []):
        if item["name"].lower() == name.lower():
            entry = {"id": item["id"], "name": item["name"], "slug": item["slug"]}
            cache[name] = entry
            return entry
    return None

def step_tags(progress, all_slugs):
    print("\n" + "="*50)
    print("STEP 1: Tags & Categories")
    print("="*50)
    done = set(progress["tags"]["done"])
    remaining = [(s, n) for s, n in all_slugs if s not in done]
    print(f"  {len(done)} already done, {len(remaining)} remaining\n")

    # Build lookup from CLASSIFICATIONS
    classify_map = {slug: (cats, tags) for slug, cats, tags in CLASSIFICATIONS}

    # Load existing organizers
    tag_cache = {}
    cat_cache = {}
    for item in api_get("/api/organizers/tags?perPage=500").get("items", []):
        tag_cache[item["name"]] = {"id": item["id"], "name": item["name"], "slug": item["slug"]}
    for item in api_get("/api/organizers/categories?perPage=500").get("items", []):
        cat_cache[item["name"]] = {"id": item["id"], "name": item["name"], "slug": item["slug"]}

    success = skip = fail = 0
    for i, (slug, name) in enumerate(remaining):
        if slug not in classify_map:
            # New recipe not in our classification list — skip tags for now
            print(f"  [{i+1}/{len(remaining)}] {name} — no classification data, skipping")
            skip += 1
            done.add(slug)
            progress["tags"]["done"] = list(done)
            save_progress(progress)
            continue

        categories, tags = classify_map[slug]
        print(f"  [{i+1}/{len(remaining)}] {name}")

        tag_entries = [get_or_create_organizer(t, tag_cache, "/api/organizers/tags") for t in tags]
        cat_entries = [get_or_create_organizer(c, cat_cache, "/api/organizers/categories") for c in categories]
        tag_entries = [e for e in tag_entries if e]
        cat_entries = [e for e in cat_entries if e]

        result = api_patch(f"/api/recipes/{slug}", {
            "tags": tag_entries,
            "recipeCategory": cat_entries,
        })
        if "slug" in result or "id" in result:
            success += 1
        else:
            print(f"    WARN: {str(result)[:80]}")
            fail += 1

        done.add(slug)
        progress["tags"]["done"] = list(done)
        save_progress(progress)
        time.sleep(0.1)

    print(f"\n  Tags done — updated: {success}, skipped: {skip}, failed: {fail}")


# ─────────────────────────────────────────────
# STEP 2: TOOLS
# ─────────────────────────────────────────────

ALL_TOOL_PATTERNS = {
    "Instant Pot": [r'\binstant pot\b', r'\binstant-pot\b', r'\bnatural release\b', r'\bquick release\b', r'\bsealing.*valve\b', r'\bventing.*position\b', r'\bpressure.*release\b', r'\binner pot\b', r'\bhigh pressure.*minutes\b', r'\bmanual.*high pressure\b'],
    "Pressure Cooker": [r'\bpressure cooker\b', r'\bpressure-cooker\b'],
    "Slow Cooker": [r'\bslow cooker\b', r'\bslow-cooker\b', r'\bcrock.?pot\b', r'\bcrock pot\b', r'\blow.*6.*hours\b', r'\blow.*8.*hours\b', r'\bhigh.*3.*hours\b', r'\bhigh.*4.*hours\b'],
    "Air Fryer": [r'\bair fry\b', r'\bair fryer\b', r'\bair-fry\b'],
    "Sheet Pan": [r'\bsheet pan\b', r'\bsheet-pan\b', r'\bbaking sheet\b', r'\brimmed.*sheet\b', r'\bparchment.*sheet\b'],
    "Dutch Oven": [r'\bdutch oven\b', r'\bdutch-oven\b'],
    "Cast Iron Skillet": [r'\bcast iron\b', r'\bcast-iron\b'],
    "Wok": [r'\bwok\b'],
    "Grill": [r'\bgrill\b', r'\bgrilling\b', r'\bcharcoal\b', r'\bgrill grates\b', r'\bgrill pan\b', r'\bpreheat.*grill\b'],
    "Blender": [r'\bblender\b', r'\bblend until\b', r'\bhigh.speed blender\b'],
    "Immersion Blender": [r'\bimmersion blender\b', r'\bhand blender\b', r'\bstick blender\b'],
    "Food Processor": [r'\bfood processor\b'],
    "Stand Mixer": [r'\bstand mixer\b', r'\belectric mixer\b', r'\bpaddle attachment\b', r'\bwhisk attachment\b', r'\bdough hook\b'],
    "Skillet": [r'\bskillet\b', r'\bfrying pan\b', r'\bsauté pan\b'],
    "Stockpot": [r'\bstockpot\b', r'\blarge pot\b', r'\bbig pot\b'],
    "Saucepan": [r'\bsaucepan\b', r'\bsmall pot\b', r'\bmedium pot\b'],
    "Bundt Pan": [r'\bbundt pan\b', r'\bbundt\b'],
    "Baking Dish": [r'\bbaking dish\b', r'\bcasserole dish\b', r'\b9x13\b', r'\b8x8\b', r'\bbaking pan\b', r'\broasting pan\b'],
    "Mortar and Pestle": [r'\bmortar.*pestle\b', r'\bmortar and pestle\b'],
    "Steamer": [r'\bsteamer basket\b', r'\bsteam.*basket\b', r'\bbamboo steamer\b'],
    "Rice Cooker": [r'\brice cooker\b'],
    "Whisk": [r'\bwhisk\b', r'\bwhisking\b', r'\bwhisked\b'],
    "Wooden Spoon": [r'\bwooden spoon\b'],
    "Spatula": [r'\bspatula\b', r'\brubber spatula\b', r'\bsilicone spatula\b'],
    "Tongs": [r'\btongs\b'],
    "Ladle": [r'\bladle\b'],
    "Colander": [r'\bcolander\b', r'\bstrainer\b', r'\bdrain.*pasta\b', r'\brinse.*strainer\b'],
    "Cutting Board": [r'\bcutting board\b', r'\bchopping board\b'],
    "Chef's Knife": [r'\bchef.s knife\b', r'\bsharp knife\b'],
    "Box Grater": [r'\bgrater\b', r'\bgrate\b', r'\bgrated\b'],
    "Microplane": [r'\bmicroplane\b'],
    "Mandoline": [r'\bmandoline\b', r'\bmandolin\b'],
    "Rolling Pin": [r'\brolling pin\b'],
    "Pastry Brush": [r'\bpastry brush\b', r'\bbaste\b', r'\bbrush.*glaze\b', r'\bbrush.*butter\b', r'\bbrush.*oil\b'],
    "Thermometer": [r'\bthermometer\b', r'\binstant.read\b', r'\bmeat thermometer\b', r'\binternal temp\b'],
    "Mixing Bowl": [r'\bmixing bowl\b', r'\blarge bowl\b', r'\bmedium bowl\b', r'\bsmall bowl\b'],
    "Zester": [r'\bzest\b', r'\bzester\b'],
    "Peeler": [r'\bvegetable peeler\b', r'\bpeel.*potato\b'],
    "Spider/Skimmer": [r'\bspider\b', r'\bskimmer\b', r'\bslotted spoon\b'],
    "Salad Spinner": [r'\bsalad spinner\b'],
    "Kitchen Shears": [r'\bkitchen shears\b', r'\bkitchen scissors\b'],
    "Meat Mallet": [r'\bmeat mallet\b', r'\bpound.*thin\b', r'\bpound.*flat\b'],
    "Wire Rack": [r'\bwire rack\b', r'\bcooling rack\b'],
    "Parchment Paper": [r'\bparchment paper\b', r'\bparchment.lined\b'],
    "Aluminum Foil": [r'\baluminum foil\b', r'\btin foil\b', r'\bfoil.lined\b', r'\bcover.*foil\b', r'\bwrap.*foil\b'],
    "Plastic Wrap": [r'\bplastic wrap\b', r'\bcling wrap\b', r'\bsaran wrap\b'],
}

def detect_tools(instruction_text):
    text = instruction_text.lower()
    found = []
    for tool, patterns in ALL_TOOL_PATTERNS.items():
        for pat in patterns:
            if re.search(pat, text):
                found.append(tool)
                break
    return found

def step_tools(progress, all_slugs):
    print("\n" + "="*50)
    print("STEP 2: Tools")
    print("="*50)
    done = set(progress["tools"]["done"])
    remaining = [(s, n) for s, n in all_slugs if s not in done]
    print(f"  {len(done)} already done, {len(remaining)} remaining\n")

    # Load tool cache
    tool_cache = {}
    for item in api_get("/api/organizers/tools?perPage=500").get("items", []):
        tool_cache[item["name"]] = {"id": item["id"], "name": item["name"], "slug": item["slug"]}

    # Check TOOL_ASSIGNMENTS for pre-computed tools (existing recipes)
    tool_map = {slug: tools for slug, tools in TOOL_ASSIGNMENTS}

    success = skip = fail = 0
    for i, (slug, name) in enumerate(remaining):
        print(f"  [{i+1}/{len(remaining)}] {name}")

        if slug in tool_map:
            # Use pre-computed assignment
            tool_names = tool_map[slug]
        else:
            # New recipe — detect from instructions
            recipe = api_get(f"/api/recipes/{slug}")
            steps = recipe.get("recipeInstructions") or []
            ings = recipe.get("recipeIngredient") or []
            text = name + " " + " ".join(s.get("text","") for s in steps) + " ".join(i.get("note","") for i in ings)
            tool_names = detect_tools(text)

        if not tool_names:
            skip += 1
            done.add(slug)
            progress["tools"]["done"] = list(done)
            save_progress(progress)
            continue

        tool_entries = [get_or_create_organizer(t, tool_cache, "/api/organizers/tools") for t in tool_names]
        tool_entries = [e for e in tool_entries if e]

        result = api_patch(f"/api/recipes/{slug}", {"tools": tool_entries})
        if "slug" in result or "id" in result:
            success += 1
        else:
            print(f"    WARN: {str(result)[:80]}")
            fail += 1

        done.add(slug)
        progress["tools"]["done"] = list(done)
        save_progress(progress)
        time.sleep(0.1)

    print(f"\n  Tools done — updated: {success}, no tools: {skip}, failed: {fail}")


# ─────────────────────────────────────────────
# STEP 3: INGREDIENTS / FOODS
# ─────────────────────────────────────────────

def get_or_create_db_item(name, cache, endpoint):
    """Get or create Foods/Units — returns full object (needed for recipe patch)."""
    key = name.lower().strip()
    if key in cache: return cache[key]
    search = api_get(f"{endpoint}?search={quote_plus(key)}&perPage=20")
    for item in search.get("items", []):
        if item["name"].lower().strip() == key:
            cache[key] = item
            return item
    result = api_post(endpoint, {"name": name.strip()})
    if result and "id" in result:
        cache[key] = result
        return result
    search2 = api_get(f"{endpoint}?search={quote_plus(key)}&perPage=20")
    for item in search2.get("items", []):
        if item["name"].lower().strip() == key:
            cache[key] = item
            return item
    return None

def load_db_cache(endpoint):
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

def step_ingredients(progress, all_slugs):
    print("\n" + "="*50)
    print("STEP 3: Ingredients & Foods")
    print("="*50)
    done = set(progress["ingredients"]["done"])
    remaining = [(s, n) for s, n in all_slugs if s not in done]
    print(f"  {len(done)} already done, {len(remaining)} remaining")

    food_cache = load_db_cache("/api/foods")
    unit_cache = load_db_cache("/api/units")
    print(f"  {len(food_cache)} foods, {len(unit_cache)} units in database\n")

    parsed_count = skipped = failed = 0

    for i, (slug, name) in enumerate(remaining):
        print(f"  [{i+1}/{len(remaining)}] {name}")
        recipe = api_get(f"/api/recipes/{slug}")
        if not recipe or "recipeIngredient" not in recipe:
            done.add(slug); progress["ingredients"]["done"] = list(done)
            save_progress(progress); continue

        ingredients = recipe.get("recipeIngredient") or []
        to_parse_idx = [j for j, ing in enumerate(ingredients) if not ing.get("food")]

        if not to_parse_idx:
            skipped += len(ingredients)
            done.add(slug); progress["ingredients"]["done"] = list(done)
            save_progress(progress); continue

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

        updated = list(ingredients)
        for k, j in enumerate(to_parse_idx):
            original = ingredients[j]
            parsed = parsed_results[k] if k < len(parsed_results) else None
            parsed_ing = (parsed or {}).get("ingredient", {}) if isinstance(parsed, dict) else {}
            upd = dict(original)

            food_name = (parsed_ing.get("food") or {}).get("name", "").strip()
            if food_name:
                food_obj = get_or_create_db_item(food_name, food_cache, "/api/foods")
                if food_obj:
                    upd["food"] = food_obj
                    parsed_count += 1
                else:
                    failed += 1
            else:
                failed += 1

            unit_name = (parsed_ing.get("unit") or {}).get("name", "").strip()
            if unit_name:
                unit_obj = get_or_create_db_item(unit_name, unit_cache, "/api/units")
                if unit_obj and unit_obj.get("id"):
                    upd["unit"] = unit_obj

            if parsed_ing.get("quantity") and parsed_ing["quantity"] != 0.0:
                upd["quantity"] = parsed_ing["quantity"]
            if parsed_ing.get("note") is not None:
                upd["note"] = parsed_ing["note"]
            upd["referenceId"] = original["referenceId"]
            updated[j] = upd
            time.sleep(0.02)

        result = api_patch(f"/api/recipes/{slug}", {"recipeIngredient": updated})
        linked = sum(1 for i in updated if i.get("food"))
        if "id" in result or "slug" in result:
            print(f"    ok {linked}/{len(updated)} linked")
        else:
            print(f"    WARN: {str(result)[:80]}")

        done.add(slug)
        progress["ingredients"]["done"] = list(done)
        save_progress(progress)
        time.sleep(0.3)

    print(f"\n  Ingredients done — linked: {parsed_count}, already done: {skipped}, failed: {failed}")


# ─────────────────────────────────────────────
# STEP 4: NUTRITION
# ─────────────────────────────────────────────

def claude_estimate_nutrition(recipe_name, ingredients, servings):
    ing_text = "\n".join(f"- {i}" for i in ingredients[:20])
    prompt = (
        f'Estimate nutrition per serving for: "{recipe_name}". Servings: {servings or "4"}.\n'
        f'Ingredients:\n{ing_text}\n\n'
        f'Respond ONLY with a JSON object with these exact string-value keys: '
        f'calories, fatContent, saturatedFatContent, unsaturatedFatContent, transFatContent, '
        f'carbohydrateContent, sugarContent, fiberContent, proteinContent, sodiumContent, cholesterolContent. '
        f'Example: {{"calories":"350","fatContent":"12","saturatedFatContent":"3",'
        f'"unsaturatedFatContent":"7","transFatContent":"0","carbohydrateContent":"45",'
        f'"sugarContent":"8","fiberContent":"5","proteinContent":"22","sodiumContent":"680","cholesterolContent":"55"}}'
    )
    r = subprocess.run(
        ["curl", "-s", "-X", "POST",
         "-H", "Content-Type: application/json",
         "-H", f"x-api-key: {os.environ.get('ANTHROPIC_API_KEY', '')}",
         "-H", "anthropic-version: 2023-06-01",
         "--data", json.dumps({
             "model": "claude-sonnet-4-20250514",
             "max_tokens": 300,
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

def step_nutrition(progress, all_slugs):
    print("\n" + "="*50)
    print("STEP 4: Nutrition")
    print("="*50)
    done = set(progress["nutrition"]["done"])
    remaining = [(s, n) for s, n in all_slugs if s not in done]
    print(f"  {len(done)} already done, {len(remaining)} remaining\n")

    estimated = skipped = failed = 0

    for i, (slug, name) in enumerate(remaining):
        print(f"  [{i+1}/{len(remaining)}] {name}")
        recipe = api_get(f"/api/recipes/{slug}")
        if not recipe:
            done.add(slug); progress["nutrition"]["done"] = list(done)
            save_progress(progress); continue

        nutrition = recipe.get("nutrition") or {}
        if nutrition.get("calories"):
            print(f"    SKIP: already has nutrition ({nutrition['calories']} cal)")
            skipped += 1
            done.add(slug); progress["nutrition"]["done"] = list(done)
            save_progress(progress); continue

        ingredients = [
            (ing.get("note") or ing.get("display") or "").strip()
            for ing in (recipe.get("recipeIngredient") or [])
            if (ing.get("note") or ing.get("display") or "").strip()
        ]
        if not ingredients:
            failed += 1
            done.add(slug); progress["nutrition"]["done"] = list(done)
            save_progress(progress); continue

        nutrition_data = claude_estimate_nutrition(name, ingredients, recipe.get("recipeYield") or "4")

        if nutrition_data and nutrition_data.get("calories"):
            result = api_patch(f"/api/recipes/{slug}", {"nutrition": nutrition_data})
            if "id" in result or "slug" in result:
                print(f"    ok {nutrition_data['calories']} cal / {nutrition_data['proteinContent']}g protein")
                estimated += 1
            else:
                print(f"    WARN patch failed: {str(result)[:80]}")
                failed += 1
        else:
            print(f"    WARN: AI returned no data")
            failed += 1

        done.add(slug)
        progress["nutrition"]["done"] = list(done)
        save_progress(progress)
        time.sleep(0.5)

    print(f"\n  Nutrition done — estimated: {estimated}, already had: {skipped}, failed: {failed}")

# ─────────────────────────────────────────────
# STEP 5: COOKBOOKS
# ─────────────────────────────────────────────

COOKBOOKS = [
    # Method
    {"name": "Instant Pot",     "description": "All Instant Pot and pressure cooker recipes",
     "queryFilterString": 'tags.slug IN ["instant-pot", "pressure-cooker"]'},
    {"name": "Quick Recipes",   "description": "Ready in 30 minutes or less",
     "queryFilterString": 'tags.slug IN ["quick"]'},
    {"name": "Easy Recipes",    "description": "Simple weeknight dinners and comfort food",
     "queryFilterString": 'tags.slug IN ["weeknight", "comfort-food"]'},
    # Nutrition-based
    {"name": "Low Calorie",     "description": "Under 400 calories per serving",
     "queryFilterString": 'nutrition.calories IS NOT NULL AND nutrition.calories < "400"'},
    {"name": "High Protein",    "description": "25g or more protein per serving",
     "queryFilterString": 'nutrition.proteinContent IS NOT NULL AND nutrition.proteinContent >= "25"'},
    {"name": "Low Carb",        "description": "Under 20g carbs per serving (keto-friendly)",
     "queryFilterString": 'nutrition.carbohydrateContent IS NOT NULL AND nutrition.carbohydrateContent < "20"'},
    # Diet
    {"name": "Vegetarian",      "description": "No meat — includes eggs and dairy",
     "queryFilterString": 'tags.slug IN ["vegetarian"]'},
    {"name": "Vegan",           "description": "Fully plant-based recipes",
     "queryFilterString": 'tags.slug IN ["vegan"]'},
    {"name": "Mediterranean",   "description": "Fish, seafood, vegetables, olive oil, legumes",
     "queryFilterString": 'tags.slug IN ["salmon", "seafood", "greek", "middle-eastern", "vegetarian"]'},
    # Healthy catch-all (kept for backwards compatibility)
    {"name": "Healthy Recipes", "description": "Lighter, Mediterranean-friendly meals",
     "queryFilterString": 'tags.slug IN ["vegetarian", "vegan", "salad"]'},
]

def step_cookbooks():
    print("\n" + "="*50)
    print("STEP 5: Cookbooks")
    print("="*50)
    existing = api_get("/api/households/cookbooks")
    existing_map = {b["name"]: b for b in existing.get("items", [])}

    for cb in COOKBOOKS:
        name = cb["name"]
        if name in existing_map:
            # Update filter in case it changed
            book_id = existing_map[name]["id"]
            api_put(f"/api/households/cookbooks/{book_id}", {
                "id": book_id, "name": name,
                "description": cb["description"],
                "public": True,
                "queryFilterString": cb["queryFilterString"],
            })
            print(f"  updated: {name!r}")
        else:
            result = api_post("/api/households/cookbooks", {
                "name": name, "description": cb["description"],
                "public": True, "queryFilterString": "",
            })
            if "id" in result:
                book_id = result["id"]
                api_put(f"/api/households/cookbooks/{book_id}", {
                    "id": book_id, "name": name,
                    "description": cb["description"],
                    "public": True,
                    "queryFilterString": cb["queryFilterString"],
                })
                print(f"  created: {name!r}")
            else:
                print(f"  FAIL: {name!r} — {result}")

    print(f"\n  Cookbooks done — {len(COOKBOOKS)} configured")


# ─────────────────────────────────────────────
# STEP 6: YIELD, SERVINGS & TIMES
# ─────────────────────────────────────────────

def step_yield_times(progress, all_slugs):
    print("\n" + "="*50)
    print("STEP 6: Yield, Servings & Times")
    print("="*50)

    if "yield_times" not in progress:
        progress["yield_times"] = {"done": [], "stats": {"estimated": 0, "normalized": 0, "skipped": 0, "failed": 0}}

    done  = set(progress["yield_times"]["done"])
    stats = progress["yield_times"]["stats"]
    remaining = [(s, n) for s, n in all_slugs if s not in done]
    print(f"  {len(done)} already done, {len(remaining)} remaining\n")

    for i, (slug, name) in enumerate(remaining):
        print(f"  [{i+1}/{len(remaining)}] {name}")

        recipe = api_get(f"/api/recipes/{slug}")
        if not recipe:
            done.add(slug); progress["yield_times"]["done"] = list(done); save_progress(progress); continue

        current_yield = recipe.get("recipeYield") or ""
        current_prep  = recipe.get("prepTime")    or ""
        current_cook  = recipe.get("cookTime")    or ""
        current_total = recipe.get("totalTime")   or ""
        categories    = [c["name"] for c in (recipe.get("recipeCategory") or [])]
        tags          = [t["name"] for t in (recipe.get("tags") or [])]

        needs_times    = not current_prep and not current_cook and not current_total
        needs_servings = not current_yield or not re.search(r"\d", current_yield)

        patch = {}

        # Normalize existing time casing regardless
        for field, val in [("prepTime", current_prep), ("cookTime", current_cook), ("totalTime", current_total)]:
            if val:
                normed = val.strip().lower()
                if normed != val:
                    patch[field] = normed

        if needs_times or needs_servings:
            print(f"    Estimating (times={'yes' if needs_times else 'no'}, servings={'yes' if needs_servings else 'no'})...")
            prompt = (
                f'For the recipe "{name}"'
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
            est = None
            try:
                data = json.loads(r.stdout)
                text = data["content"][0]["text"].strip().replace("```json","").replace("```","").strip()
                est = json.loads(text)
            except:
                pass

            if est:
                if needs_servings and est.get("servings"):
                    try:
                        n = int(float(str(est["servings"])))
                        patch["recipeYield"] = f"{n} servings"
                    except:
                        pass
                if needs_times:
                    if est.get("prepTime"):  patch["prepTime"]  = est["prepTime"].strip().lower()
                    if est.get("cookTime"):  patch["cookTime"]  = est["cookTime"].strip().lower()
                    if est.get("totalTime"): patch["totalTime"] = est["totalTime"].strip().lower()
                stats["estimated"] += 1
            else:
                print(f"    WARN: AI returned no data")
                stats["failed"] += 1

        if patch:
            result = api_patch(f"/api/recipes/{slug}", patch)
            if "id" in result or "slug" in result:
                parts = []
                if "recipeYield" in patch: parts.append(f"yield={patch['recipeYield']!r}")
                if "prepTime"    in patch: parts.append(f"prep={patch['prepTime']!r}")
                if "cookTime"    in patch: parts.append(f"cook={patch['cookTime']!r}")
                if "totalTime"   in patch: parts.append(f"total={patch['totalTime']!r}")
                print(f"    ok — {', '.join(parts)}")
            else:
                print(f"    WARN patch failed: {str(result)[:100]}")
                stats["failed"] += 1
        else:
            print(f"    SKIP: already complete")
            stats["skipped"] += 1

        done.add(slug)
        progress["yield_times"]["done"]  = list(done)
        progress["yield_times"]["stats"] = stats
        save_progress(progress)
        time.sleep(0.4)

    print(f"\n  Yield/times done — estimated: {stats['estimated']}, normalized: {stats['normalized']}, skipped: {stats['skipped']}, failed: {stats['failed']}")


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────

def main():
    # Parse optional --step argument
    step_filter = None
    if "--step" in sys.argv:
        idx = sys.argv.index("--step")
        if idx + 1 < len(sys.argv):
            step_filter = sys.argv[idx + 1].lower()

    print("╔══════════════════════════════════════════╗")
    print("║       Mealie Recipe Enricher             ║")
    print("║  your-mealie-instance.com                ║")
    print("╚══════════════════════════════════════════╝")

    progress = load_progress()

    print("\nFetching recipe list...")
    all_slugs = fetch_all_slugs()
    print(f"  {len(all_slugs)} total recipes in Mealie")

    if step_filter:
        print(f"\nRunning single step: {step_filter}")

    if not step_filter or step_filter == "tags":
        step_tags(progress, all_slugs)

    if not step_filter or step_filter == "tools":
        step_tools(progress, all_slugs)

    if not step_filter or step_filter == "ingredients":
        step_ingredients(progress, all_slugs)

    if not step_filter or step_filter == "nutrition":
        step_nutrition(progress, all_slugs)

    if not step_filter or step_filter == "yield_times":
        step_yield_times(progress, all_slugs)

    if not step_filter or step_filter == "cookbooks":
        step_cookbooks()

    print("\n╔══════════════════════════════════════════╗")
    print("║  All steps complete!                     ║")
    print("╚══════════════════════════════════════════╝")
    print(f"\nProgress saved to {PROGRESS_FILE}")
    print("Re-run anytime — only new/unenriched recipes will be processed.")

if __name__ == "__main__":
    main()
