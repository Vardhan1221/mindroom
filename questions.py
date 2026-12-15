"""Curated question bank, Mind-Read prompts, and human-friendly number parser."""

from __future__ import annotations

import math
import re
from typing import Any

# Multipliers supported in user guesses (supports international + Indian units)
MULTIPLIERS: dict[str, float] = {
    "k": 1_000,
    "thousand": 1_000,
    "l": 100_000,
    "lac": 100_000,
    "lacs": 100_000,
    "lakh": 100_000,
    "lakhs": 100_000,
    "m": 1_000_000,
    "mn": 1_000_000,
    "million": 1_000_000,
    "millions": 1_000_000,
    "cr": 10_000_000,
    "crore": 10_000_000,
    "crores": 10_000_000,
    "b": 1_000_000_000,
    "bn": 1_000_000_000,
    "billion": 1_000_000_000,
    "billions": 1_000_000_000,
    "t": 1_000_000_000_000,
    "tn": 1_000_000_000_000,
    "trillion": 1_000_000_000_000,
    "trillions": 1_000_000_000_000,
}

_NUMBER_RE = re.compile(
    r"^\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?)\s*([a-zA-Z]*)\s*$"
)


def parse_human_number(raw: Any) -> float | None:
    """Parse human-friendly numbers like '25M', '1.5 crore', '400k', '1,200,000'."""
    if isinstance(raw, (int, float)):
        val = float(raw)
        return val if math.isfinite(val) else None
    if not isinstance(raw, str):
        return None
    cleaned = raw.strip().replace(",", "").replace("_", "").replace(" ", "")
    if not cleaned:
        return None
    match = _NUMBER_RE.match(cleaned)
    if not match:
        return None
    num_part, suffix = match.groups()
    try:
        base = float(num_part)
    except ValueError:
        return None
    if not math.isfinite(base):
        return None
    if not suffix:
        return base
    mult = MULTIPLIERS.get(suffix.lower())
    if mult is None:
        return None
    result = base * mult
    return result if math.isfinite(result) else None


def format_human_number(value: float) -> str:
    """Format a numeric value compactly for display."""
    if not math.isfinite(value):
        return str(value)
    abs_val = abs(value)
    if abs_val >= 1_000_000_000_000:
        return f"{value / 1_000_000_000_000:.2f}".rstrip("0").rstrip(".") + "T"
    if abs_val >= 1_000_000_000:
        return f"{value / 1_000_000_000:.2f}".rstrip("0").rstrip(".") + "B"
    if abs_val >= 1_000_000:
        return f"{value / 1_000_000:.2f}".rstrip("0").rstrip(".") + "M"
    if abs_val >= 10_000:
        return f"{value / 1_000:.1f}".rstrip("0").rstrip(".") + "K"
    if abs_val >= 100:
        return f"{round(value):,}"
    if abs_val == int(abs_val):
        return str(int(value))
    return f"{value:.2f}".rstrip("0").rstrip(".")


CATEGORIES: dict[str, str] = {
    "all": "All Topics (Mix)",
    "everyday": "Everyday World",
    "tech": "Tech & Internet",
    "food_pop": "Food & Pop Culture",
    "nature_space": "Nature & Space",
    "india_global": "India & Global Scale",
}

FERMI_QUESTIONS: list[dict[str, Any]] = [
    # --- Everyday World ---
    {
        "id": "shoes_per_day",
        "category": "everyday",
        "prompt": "How many pairs of shoes are manufactured worldwide every single day?",
        "unit": "pairs / day",
        "answer": 65_000_000,
        "answerDisplay": "~65 million pairs/day",
        "hint": "World population is ~8.1B, and on average people go through ~3 pairs a year.",
        "explanation": "Roughly 24 billion pairs of shoes are made globally each year. Divide 24B by 365 days -> ~65.7 million pairs per day!",
    },
    {
        "id": "flights_in_air",
        "category": "everyday",
        "prompt": "At any given moment, roughly how many commercial airplanes are in the sky worldwide?",
        "unit": "planes in the air",
        "answer": 12_000,
        "answerDisplay": "~12,000 planes",
        "hint": "Around 100,000 commercial flights take off each day, averaging ~2.5 to 3 hours per flight.",
        "explanation": "100,000 flights/day * (2.8 hours / 24 hours) ≈ 11,600 planes airborne at once (peaks around 14,000, averages ~12,000).",
    },
    {
        "id": "golf_balls_bus",
        "category": "everyday",
        "prompt": "How many standard golf balls can fit inside an empty standard school bus?",
        "unit": "golf balls",
        "answer": 500_000,
        "answerDisplay": "~500,000 golf balls",
        "hint": "A school bus interior is roughly 2.4m wide, 2m tall, and 10m long (~48 cubic meters).",
        "explanation": "Bus volume ≈ 48 m³ = 48,000,000 cm³. A golf ball + packing air takes ~95 cm³ (74% packing efficiency), giving ~500,000 balls!",
    },
    {
        "id": "piano_tuners_nyc",
        "category": "everyday",
        "prompt": "The classic Fermi problem: roughly how many active piano tuners work in New York City?",
        "unit": "piano tuners",
        "answer": 200,
        "answerDisplay": "~200 tuners",
        "hint": "NYC has ~8.5M people (~3.5M households). Maybe 1 in 40 households or venues has a piano tuned once a year.",
        "explanation": "~100,000 pianos * 1 tuning/yr = 100,000 tunings. One tuner does ~2–3/day * 250 days ≈ 600/yr. 100,000 / 600 ≈ 170–220 tuners.",
    },
    {
        "id": "steps_lifetime",
        "category": "everyday",
        "prompt": "How many total steps does an average moderately active person walk in an 80-year lifetime?",
        "unit": "steps",
        "answer": 200_000_000,
        "answerDisplay": "~200 million steps",
        "hint": "An average person walks roughly 6,500–7,500 steps per day across their life.",
        "explanation": "7,000 steps/day * 365 days * ~78 walking years ≈ 199 million steps — roughly 4 times around the Earth!",
    },
    {
        "id": "blinks_per_day",
        "category": "everyday",
        "prompt": "How many times does the average human blink in a single day?",
        "unit": "blinks / day",
        "answer": 17_000,
        "answerDisplay": "~17,000 blinks/day",
        "hint": "You are awake ~16 hours a day and blink roughly 15–20 times per minute.",
        "explanation": "16 hours * 60 mins = 960 awake minutes. At ~17 blinks/min, 960 * 17 ≈ 16,320 blinks (roughly 15,000–20,000/day).",
    },
    {
        "id": "books_published_year",
        "category": "everyday",
        "prompt": "How many new book titles (including self-published) are published globally every year?",
        "unit": "book titles / year",
        "answer": 4_000_000,
        "answerDisplay": "~4 million titles/year",
        "hint": "Traditional publishers release ~500k–1M titles, plus millions of e-books and print-on-demand titles.",
        "explanation": "Combining traditional publishing (~2.2M ISBNs) and digital/self-publishing pushes global annual new titles to ~4 million.",
    },
    {
        "id": "tennis_balls_wimbledon",
        "category": "everyday",
        "prompt": "How many tennis balls are used during the entire 2-week Wimbledon tournament?",
        "unit": "tennis balls",
        "answer": 55_000,
        "answerDisplay": "~55,000 balls",
        "hint": "Over 650 matches are played, and new cans of 6 balls are opened every 7–9 games.",
        "explanation": "Wimbledon orders ~54,000–55,000 official Slazenger balls each year across qualifying, practice, and main-draw matches.",
    },
    {
        "id": "cars_produced_year",
        "category": "everyday",
        "prompt": "How many passenger cars and commercial vehicles are manufactured worldwide each year?",
        "unit": "vehicles / year",
        "answer": 90_000_000,
        "answerDisplay": "~90 million vehicles/year",
        "hint": "Roughly 1.5 billion vehicles are on roads globally, lasting around 15 years on average.",
        "explanation": "Global annual auto production sits right around 90–94 million vehicles per year (China alone makes ~30M).",
    },
    {
        "id": "toothbrushes_sold_year",
        "category": "everyday",
        "prompt": "How many manual + electric toothbrushes are sold worldwide every year?",
        "unit": "toothbrushes / year",
        "answer": 3_500_000_000,
        "answerDisplay": "~3.5 billion / year",
        "hint": "Dentists recommend changing every 3 months, though most of the 8B global population buys far fewer.",
        "explanation": "Around 3.5 billion plastic/manual toothbrushes are produced and sold globally each year (~0.45 per person on Earth).",
    },
    # --- Tech & Internet ---
    {
        "id": "google_searches_min",
        "category": "tech",
        "prompt": "How many Google searches happen worldwide every single minute?",
        "unit": "searches / minute",
        "answer": 6_000_000,
        "answerDisplay": "~6 million searches/min",
        "hint": "Google processes roughly 8.5 to 9 billion searches every day.",
        "explanation": "8.5 billion searches / 1,440 minutes in a day ≈ 5.9 million searches every minute (~100,000 per second!).",
    },
    {
        "id": "youtube_hours_min",
        "category": "tech",
        "prompt": "How many hours of new video are uploaded to YouTube every single minute?",
        "unit": "hours of video / min",
        "answer": 500,
        "answerDisplay": "~500 hours/minute",
        "hint": "Over 30,000 hours of video hit YouTube servers every hour.",
        "explanation": "YouTube officially reports 500+ hours of content uploaded every minute — that's 720,000 hours of new video daily!",
    },
    {
        "id": "emails_per_day",
        "category": "tech",
        "prompt": "How many emails (including spam & newsletters) are sent worldwide every day?",
        "unit": "emails / day",
        "answer": 350_000_000_000,
        "answerDisplay": "~350 billion emails/day",
        "hint": "There are ~4.5 billion email users globally, and automated alerts/newsletters dominate volume.",
        "explanation": "At ~347–361 billion emails per day globally, that averages roughly 75–80 emails sent per email user daily (mostly automated!).",
    },
    {
        "id": "whatsapp_messages_day",
        "category": "tech",
        "prompt": "How many WhatsApp messages are sent around the world every single day?",
        "unit": "messages / day",
        "answer": 140_000_000_000,
        "answerDisplay": "~140 billion messages/day",
        "hint": "WhatsApp has ~2.8 billion users; average active user sends ~50 messages/day.",
        "explanation": "2.8B users * ~50 messages/day ≈ 140 billion messages daily across chats and groups!",
    },
    {
        "id": "smartphones_sold_year",
        "category": "tech",
        "prompt": "How many new smartphones are shipped globally in a full year?",
        "unit": "smartphones / year",
        "answer": 1_200_000_000,
        "answerDisplay": "~1.2 billion phones/year",
        "hint": "About 5 billion people use phones and upgrade roughly once every 3–4 years.",
        "explanation": "Global smartphone shipments average ~1.17 to 1.24 billion units per year.",
    },
    {
        "id": "photos_taken_day",
        "category": "tech",
        "prompt": "How many photos are taken on smartphones worldwide every single day?",
        "unit": "photos / day",
        "answer": 5_000_000_000,
        "answerDisplay": "~5 billion photos/day",
        "hint": "About 5 billion smartphone owners take roughly 1 photo per day on average (including screenshots!).",
        "explanation": "Estimates put annual global photography around 1.8–2 trillion photos/year, which is ~5 billion photos every day!",
    },
    {
        "id": "github_repos",
        "category": "tech",
        "prompt": "Roughly how many total repositories (public + private) exist on GitHub?",
        "unit": "repositories",
        "answer": 420_000_000,
        "answerDisplay": "~420 million repos",
        "hint": "GitHub has over 100 million developers, each creating ~4 repos on average.",
        "explanation": "GitHub passed 420 million total repositories across 100M+ developers.",
    },
    {
        "id": "wikipedia_articles_en",
        "category": "tech",
        "prompt": "How many articles are on English Wikipedia right now?",
        "unit": "articles",
        "answer": 6_900_000,
        "answerDisplay": "~6.9 million articles",
        "hint": "It crossed 6 million back in 2020 and grows by ~150k–200k articles a year.",
        "explanation": "English Wikipedia holds around 6.9 million articles (with ~64 million across all language editions combined).",
    },
    # --- Food & Pop Culture ---
    {
        "id": "coca_cola_servings_day",
        "category": "food_pop",
        "prompt": "How many servings of Coca-Cola company beverages are consumed worldwide every day?",
        "unit": "servings / day",
        "answer": 2_200_000_000,
        "answerDisplay": "~2.2 billion servings/day",
        "hint": "Roughly 1 in 4 people on Earth drinks a Coke-owned beverage (water, juice, soda) each day.",
        "explanation": "The Coca-Cola Company reports ~2.2 billion servings of its drinks consumed daily across 200+ countries!",
    },
    {
        "id": "coffee_cups_day",
        "category": "food_pop",
        "prompt": "How many cups of coffee are drunk worldwide every single day?",
        "unit": "cups / day",
        "answer": 2_250_000_000,
        "answerDisplay": "~2.25 billion cups/day",
        "hint": "About 1 billion regular coffee drinkers average ~2 cups per day.",
        "explanation": "Global coffee consumption is around 2 to 2.5 billion cups per day (~2.25B midpoint).",
    },
    {
        "id": "pizzas_usa_day",
        "category": "food_pop",
        "prompt": "How many pizzas are eaten in the United States on an average day?",
        "unit": "pizzas / day",
        "answer": 8_000_000,
        "answerDisplay": "~8 million pizzas/day",
        "hint": "About 330M Americans eat ~3 billion pizzas a year (~9 pizzas per person/year).",
        "explanation": "Roughly 3 billion pizzas are sold/eaten in the US annually. 3B / 365 ≈ 8.2 million pizzas per day (~350 slices per second!).",
    },
    {
        "id": "mcdonalds_burgers_day",
        "category": "food_pop",
        "prompt": "How many customers visit McDonald's restaurants worldwide every single day?",
        "unit": "customers / day",
        "answer": 70_000_000,
        "answerDisplay": "~70 million customers/day",
        "hint": "McDonald's has ~42,000 stores globally, each serving ~1,600–1,700 customers per day.",
        "explanation": "42,000 locations * ~1,650 customers/day ≈ 69–70 million customers daily — nearly 1% of the world's population!",
    },
    {
        "id": "lego_bricks_made_year",
        "category": "food_pop",
        "prompt": "How many individual LEGO pieces does LEGO manufacture in a year?",
        "unit": "LEGO bricks / year",
        "answer": 60_000_000_000,
        "answerDisplay": "~60 billion pieces/year",
        "hint": "LEGO makes over 100,000 pieces every minute across its factories.",
        "explanation": "LEGO molds roughly 55–65 billion pieces every year (~114,000 bricks per minute!).",
    },
    {
        "id": "spotify_tracks",
        "category": "food_pop",
        "prompt": "How many songs/tracks are in Spotify's music catalog?",
        "unit": "tracks",
        "answer": 100_000_000,
        "answerDisplay": "~100 million tracks",
        "hint": "About 60,000–100,000 new tracks are uploaded every day, accumulating over ~18 years.",
        "explanation": "Spotify's catalog crossed 100 million tracks (plus millions of podcast episodes).",
    },
    {
        "id": "eggs_laid_world_day",
        "category": "food_pop",
        "prompt": "How many chicken eggs are produced worldwide every single day?",
        "unit": "eggs / day",
        "answer": 4_500_000_000,
        "answerDisplay": "~4.5 billion eggs/day",
        "hint": "Global egg production is around 1.65 trillion eggs per year (~200 eggs per person/year).",
        "explanation": "1.65 trillion eggs/year ÷ 365 ≈ 4.52 billion eggs every single day!",
    },
    # --- Nature & Space ---
    {
        "id": "lightning_strikes_day",
        "category": "nature_space",
        "prompt": "How many times does lightning strike Earth every single day?",
        "unit": "lightning strikes / day",
        "answer": 8_600_000,
        "answerDisplay": "~8.6 million strikes/day",
        "hint": "Scientists measure about 100 lightning strikes per second globally.",
        "explanation": "100 strikes/sec * 86,400 seconds/day = 8,640,000 lightning strikes every day!",
    },
    {
        "id": "heartbeats_lifetime",
        "category": "nature_space",
        "prompt": "How many times does a human heart beat in an 80-year lifetime?",
        "unit": "heartbeats",
        "answer": 3_000_000_000,
        "answerDisplay": "~3 billion beats",
        "hint": "Resting heart rate averages ~70 beats per minute across 80 years.",
        "explanation": "70 beats/min * 60 min * 24 hr * 365 days * 80 yrs ≈ 2.94 billion beats!",
    },
    {
        "id": "trees_on_earth",
        "category": "nature_space",
        "prompt": "Roughly how many trees are currently growing on planet Earth?",
        "unit": "trees",
        "answer": 3_000_000_000_000,
        "answerDisplay": "~3 trillion trees",
        "hint": "There are roughly 350–400 trees for every single human alive.",
        "explanation": "A landmark Nature study estimated Earth has ~3.04 trillion trees (~380 trees per person).",
    },
    {
        "id": "eiffel_tower_elephants",
        "category": "nature_space",
        "prompt": "The Eiffel Tower's total weight (iron + structure) equals about how many adult African elephants?",
        "unit": "elephants",
        "answer": 1_700,
        "answerDisplay": "~1,700 elephants",
        "hint": "The Eiffel Tower weighs ~10,100 metric tons; an adult elephant weighs ~6 tons.",
        "explanation": "10,100 tons / 6 tons per elephant ≈ 1,683 adult elephants!",
    },
    {
        "id": "earth_to_moon_paper",
        "category": "nature_space",
        "prompt": "If you could fold a 0.1 mm sheet of paper in half repeatedly, how many folds to reach the Moon (~384,400 km)?",
        "unit": "folds",
        "answer": 42,
        "answerDisplay": "42 folds!",
        "hint": "Exponential growth! 0.1mm * 2^N = 384,400,000,000 mm.",
        "explanation": "2^42 * 0.1mm ≈ 439,800 km — just past the Moon! Just 42 folds!",
    },
    {
        "id": "ants_on_earth",
        "category": "nature_space",
        "prompt": "Scientists estimate roughly how many individual ants live on Earth right now?",
        "unit": "ants",
        "answer": 20_000_000_000_000_000,
        "answerDisplay": "~20 quadrillion (2e16)",
        "hint": "There are roughly 2.5 million ants for every single human on the planet.",
        "explanation": "A 2022 PNAS study estimated ~20 quadrillion (20,000,000 billion) ants — about 2.5M per person!",
    },
    {
        "id": "stars_milky_way",
        "category": "nature_space",
        "prompt": "Roughly how many stars are in our Milky Way galaxy?",
        "unit": "stars",
        "answer": 200_000_000_000,
        "answerDisplay": "~200 billion stars",
        "hint": "Astronomers estimate somewhere between 100 billion and 400 billion stars.",
        "explanation": "Best estimates place the Milky Way at ~100–400 billion stars, with ~200 billion as the classic midpoint.",
    },
    {
        "id": "raindrops_1_inch_acre",
        "category": "nature_space",
        "prompt": "How many liters of water fall on 1 square kilometer during a heavy 10mm rainstorm?",
        "unit": "liters",
        "answer": 10_000_000,
        "answerDisplay": "10 million liters",
        "hint": "1 sq km = 1,000,000 sq meters. 10mm = 0.01m depth. 1 cubic meter = 1,000 liters.",
        "explanation": "1,000,000 m² * 0.01m = 10,000 m³ of water. Times 1,000 L/m³ = exactly 10,000,000 liters!",
    },
    # --- India & Global Scale ---
    {
        "id": "indian_railways_passengers_day",
        "category": "india_global",
        "prompt": "How many passengers ride Indian Railways trains on an average day?",
        "unit": "passengers / day",
        "answer": 23_000_000,
        "answerDisplay": "~23 million (2.3 crore)",
        "hint": "Over 13,000 passenger trains run daily — roughly the entire population of Australia every single day!",
        "explanation": "Indian Railways carries ~22–24 million passengers daily (~8.4 billion passenger trips a year).",
    },
    {
        "id": "upi_transactions_month",
        "category": "india_global",
        "prompt": "How many UPI digital payment transactions happen in India in a single month?",
        "unit": "transactions / month",
        "answer": 16_000_000_000,
        "answerDisplay": "~16 billion / month",
        "hint": "That's over 500 million UPI scans and transfers every single day!",
        "explanation": "NPCI data shows UPI processing ~15–17 billion transactions per month (~500M+ every day).",
    },
    {
        "id": "chai_cups_india_day",
        "category": "india_global",
        "prompt": "Roughly how many cups of chai/tea are consumed across India every single day?",
        "unit": "cups / day",
        "answer": 1_000_000_000,
        "answerDisplay": "~1 billion cups/day",
        "hint": "Out of 1.4B Indians, roughly 70% of adults/teens drink 1–2 cups daily.",
        "explanation": "Tea Board & industry estimates put Indian tea consumption around ~1 billion cups every single day!",
    },
    {
        "id": "births_world_day",
        "category": "india_global",
        "prompt": "How many babies are born across the entire world every single day?",
        "unit": "births / day",
        "answer": 365_000,
        "answerDisplay": "~365,000 births/day",
        "hint": "Around 133 million babies are born globally each year.",
        "explanation": "~133M births / 365 days ≈ 365,000 babies born every single day (~4.2 babies every second)!",
    },
    {
        "id": "bikes_amsterdam",
        "category": "india_global",
        "prompt": "Roughly how many bicycles are in the city of Amsterdam (which has ~900,000 residents)?",
        "unit": "bicycles",
        "answer": 900_000,
        "answerDisplay": "~900,000 bicycles",
        "hint": "Amsterdam famously has roughly one bicycle per resident!",
        "explanation": "City estimates put Amsterdam around 880,000–900,000 bikes — nearly 1:1 with its ~920,000 residents.",
    },
    {
        "id": "languages_in_world",
        "category": "india_global",
        "prompt": "How many distinct living languages are currently spoken across the world?",
        "unit": "languages",
        "answer": 7_150,
        "answerDisplay": "~7,150 languages",
        "hint": "Papua New Guinea alone has ~840; India has 450+; Indonesia has 700+.",
        "explanation": "Ethnologue catalogs roughly 7,150 living languages globally (though 23 languages account for >50% of speakers!).",
    },
    {
        "id": "flights_delhi_airport_day",
        "category": "india_global",
        "prompt": "How many aircraft takeoffs and landings happen at Delhi's IGI Airport on an average day?",
        "unit": "takeoffs & landings / day",
        "answer": 1_300,
        "answerDisplay": "~1,300 movements/day",
        "hint": "Across 4 runways, that's almost 1 takeoff or landing every minute.",
        "explanation": "Delhi IGI handles ~1,250–1,350 air traffic movements per day (~470,000+ flights/year).",
    },
]


MIND_READ_ROUNDS: list[dict[str, Any]] = [
    {
        "id": "two_thirds_avg",
        "type": "two_thirds",
        "title": "2/3 of the Average",
        "prompt": "Pick a whole number from 0 to 100. Whoever gets closest to TWO-THIRDS (2/3) of the room's average wins!",
        "min": 0,
        "max": 100,
        "explanation": "Classic Keynesian Beauty Contest! Naive average is 50 -> 2/3 is 33. Smart players guess 22 -> overthinkers guess 15 -> Nash equilibrium is 0!",
    },
    {
        "id": "lowest_unique",
        "type": "lowest_unique",
        "title": "Lowest Unique Number",
        "prompt": "Pick a number from 1 to 15. The LOWEST number picked by ONLY ONE player wins!",
        "min": 1,
        "max": 15,
        "explanation": "Everyone wants 1, so 1 usually collides! Often 2, 3, or 4 sneaks through alone — unless everyone thinks that too!",
    },
    {
        "id": "greed_dice",
        "type": "greed_limit",
        "title": "Don't Break the Pot",
        "prompt": "Pick a number from 1 to 10. Everyone gets the points they asked for — UNLESS the room's average exceeds 6.0, in which case EVERYONE gets 0!",
        "min": 1,
        "max": 10,
        "explanation": "Social dilemma! If everyone picks 6, everyone wins 600 pts. If too many get greedy and pick 9 or 10, the pot crashes to zero!",
    },
    {
        "id": "highest_unique",
        "type": "highest_unique",
        "title": "Highest Unique Bid",
        "prompt": "Pick a number from 1 to 12. If NOBODY else picks your number, you earn (your number × 100) pts. Duplicate picks score 0!",
        "min": 1,
        "max": 12,
        "explanation": "12 is the fattest prize (1,200 pts), which makes it the deadliest trap. Do you bluff low or dare high?",
    },
    {
        "id": "ninety_percent_avg",
        "type": "target_multiplier",
        "multiplier": 1.5,
        "title": "1.5x the Average (Ceiling 100)",
        "prompt": "Pick a number from 0 to 100. Closest to 1.5x the room's average (capped at 100) wins!",
        "min": 0,
        "max": 100,
        "explanation": "Unlike 2/3 of the average, 1.5x pushes everyone UP! If people guess 60, 1.5x is 90 — so Nash equilibrium sits right at 100!",
    },
    {
        "id": "minority_1_to_3",
        "type": "minority_choice",
        "title": "Minority Rule",
        "prompt": "Pick Option 1, 2, or 3. Everyone in the SMALLEST non-empty group wins 1,000 points!",
        "min": 1,
        "max": 3,
        "explanation": "Reverse psychology at its finest: whichever choice feels 'least obvious' becomes obvious!",
    },
]


POLL_ORACLE_ROUNDS: list[dict[str, Any]] = [
    {
        "id": "poll_notif_ignore",
        "title": "Notification Ninja",
        "prompt": "Have you ever read someone's message from the notification preview on purpose so you wouldn't get a 'Seen' / blue tick?",
        "yesLabel": "Guilty (Yes)",
        "noLabel": "Never (No)",
    },
    {
        "id": "poll_no_phone_week",
        "title": "Digital Detox Dare",
        "prompt": "Would you survive 7 straight days with ZERO phone, laptop, or internet for ₹1,00,000?",
        "yesLabel": "Easy Yes",
        "noLabel": "No Way",
    },
    {
        "id": "poll_delete_browser",
        "title": "Search History Panic",
        "prompt": "If your friends got full access to your entire Google & AI chat history from the past year for ₹50,000, would you accept?",
        "yesLabel": "Deal! Show it",
        "noLabel": "Keep my ₹0",
    },
    {
        "id": "poll_zombie_survive",
        "title": "Apocalypse Ego",
        "prompt": "Do you genuinely believe you would survive LONGER in a zombie apocalypse than the average person in this room?",
        "yesLabel": "Yes, I'd carry",
        "noLabel": "Nope, I'm doomed",
    },
    {
        "id": "poll_time_travel",
        "title": "Past vs Future",
        "prompt": "If you get a one-way time machine ticket (no coming back), would you travel 200 years into the FUTURE instead of 200 years into the PAST?",
        "yesLabel": "Go to Future",
        "noLabel": "Go to Past",
    },
    {
        "id": "poll_alarm_snooze",
        "title": "Snooze Serial Offender",
        "prompt": "Do you set 3 or more alarms in the morning just to wake up once?",
        "yesLabel": "Yes (5+ alarms)",
        "noLabel": "One-tap riser",
    },
    {
        "id": "poll_chai_coffee",
        "title": "The Ultimate Brew",
        "prompt": "If you had to give up one FOREVER: would you keep Chai/Tea over Coffee?",
        "yesLabel": "Keep Chai/Tea",
        "noLabel": "Keep Coffee",
    },
    {
        "id": "poll_lottery_split",
        "title": "Secret Billionaire",
        "prompt": "If you won ₹50 Crore tomorrow, would you keep it completely secret even from your closest friends?",
        "yesLabel": "Total Secret",
        "noLabel": "Tell the Squad",
    },
    {
        "id": "poll_pineapple_pizza",
        "title": "Culinary Courtroom",
        "prompt": "Is pineapple on pizza actually good (or at least totally acceptable)?",
        "yesLabel": "Yes, it works!",
        "noLabel": "Crime against food",
    },
    {
        "id": "poll_mind_reader",
        "title": "Curse or Blessing",
        "prompt": "If you could hear everyone's honest unspoken thoughts about you whenever you make eye contact, would you want that power?",
        "yesLabel": "Yes, give it",
        "noLabel": "Ignorance is bliss",
    },
]


BRAIN_TRAPS: list[dict[str, Any]] = [
    {
        "id": "trap_bat_ball",
        "title": "The Bat & Ball Trap",
        "prompt": "A bat and a ball together cost ₹110. The bat costs ₹100 MORE than the ball. How much does the ball cost?",
        "options": ["₹10", "₹5", "₹15", "₹5.50"],
        "correctIndex": 1,
        "explanation": "If the ball were ₹10, the bat (₹100 more) would be ₹110 -> total ₹120! Ball = ₹5, Bat = ₹105 -> ₹105 + ₹5 = ₹110!",
    },
    {
        "id": "trap_machines",
        "title": "Widget Factory",
        "prompt": "If it takes 5 machines 5 minutes to make 5 widgets, how long would it take 100 machines to make 100 widgets?",
        "options": ["100 minutes", "20 minutes", "5 minutes", "1 minute"],
        "correctIndex": 2,
        "explanation": "Each machine makes 1 widget in 5 minutes. Put 100 machines in parallel and all 100 finish in 5 minutes!",
    },
    {
        "id": "trap_lily_pad",
        "title": "Doubling Lily Pads",
        "prompt": "A patch of lily pads doubles in size every day. If it takes 48 days to cover the entire lake, how many days did it take to cover HALF the lake?",
        "options": ["24 days", "47 days", "36 days", "46 days"],
        "correctIndex": 1,
        "explanation": "Because it doubles each day, the day right before Day 48 (Day 47) it must have been half the size!",
    },
    {
        "id": "trap_monty_hall",
        "title": "The Game Show Switch",
        "prompt": "3 closed doors: 1 hides a car, 2 hide goats. You pick Door 1. Host opens Door 3 showing a goat, and offers to switch to Door 2. What's your win chance if you SWITCH?",
        "options": ["50%", "33.3%", "66.7%", "75%"],
        "correctIndex": 2,
        "explanation": "Your original pick had a 1/3 chance of being right (and 2/3 chance the car was behind the other two doors). Switching captures that full 2/3 (66.7%)!",
    },
    {
        "id": "trap_birthday_paradox",
        "title": "Birthday Paradox",
        "prompt": "How many random people do you need in a room for there to be a GREATER than 50% chance that two of them share the same birthday?",
        "options": ["183 people", "75 people", "23 people", "50 people"],
        "correctIndex": 2,
        "explanation": "With just 23 people, there are 253 pairs of people to compare — giving a 50.7% chance of a shared birthday!",
    },
    {
        "id": "trap_race_overtake",
        "title": "Marathon Sprint",
        "prompt": "You're running in a race and you overtake the person currently in 2nd place. What place are you in now?",
        "options": ["1st place", "2nd place", "3rd place", "Depends on lap"],
        "correctIndex": 1,
        "explanation": "You passed the person in 2nd place, so you took their spot — 2nd place! (1st place is still ahead of you!)",
    },
    {
        "id": "trap_clock_hands",
        "title": "Clock Overlap",
        "prompt": "In a full 24-hour day, how many times do the hour hand and minute hand of a standard analog clock overlap?",
        "options": ["24 times", "22 times", "12 times", "48 times"],
        "correctIndex": 1,
        "explanation": "The minute hand laps the hour hand 11 times every 12 hours (because the hour hand moves too!) -> 22 overlaps in 24 hours!",
    },
    {
        "id": "trap_rope_earth",
        "title": "Rope Around Earth",
        "prompt": "Imagine a rope wrapped tightly around Earth's equator (40,000 km). You add just 6.28 meters to the rope and lift it evenly everywhere. How high off the ground does it float?",
        "options": ["0.0001 mm (microscopic)", "1 centimeter", "1 meter!", "10 meters"],
        "correctIndex": 2,
        "explanation": "Circumference = 2πr! Adding ΔC = 2π meters increases the radius by Δr = ΔC / (2π) = 1 full meter — no matter how big Earth is!",
    },
    {
        "id": "trap_coin_streak",
        "title": "Fair Coin Psychology",
        "prompt": "You flip a fair coin 5 times and get HEADS 5 times in a row (H-H-H-H-H). On the 6th flip, what is the probability of getting TAILS?",
        "options": ["Higher than 50% (due for Tails)", "50% exactly", "Lower than 50% (hot streak)", "1.56%"],
        "correctIndex": 1,
        "explanation": "Coins have no memory! That's the classic Gambler's Fallacy — every single flip remains exactly 50/50.",
    },
    {
        "id": "trap_potato_water",
        "title": "The Potato Paradox",
        "prompt": "You have 100 kg of potatoes that are 99% water. They dry out until they are 98% water. How much do the potatoes weigh now?!",
        "options": ["99 kg", "98 kg", "50 kg", "75 kg"],
        "correctIndex": 2,
        "explanation": "Initially there is 1 kg of solid potato + 99 kg water. If 1 kg solid is now 2% of total weight (since 98% is water), 1 kg / 0.02 = 50 kg!",
    },
]
