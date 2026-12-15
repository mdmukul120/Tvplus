"""Category registry.

The crawler discovers categories dynamically from https://apkpure.com/app and
https://apkpure.com/game. This list is the offline fallback (and is used to
give every category a stable slug/name even when discovery is blocked).
"""

APP_CATEGORIES = {
    "art_and_design": "Art & Design",
    "auto_and_vehicles": "Auto & Vehicles",
    "beauty": "Beauty",
    "books_and_reference": "Books & Reference",
    "business": "Business",
    "comics": "Comics",
    "communication": "Communication",
    "dating": "Dating",
    "education": "Education",
    "entertainment": "Entertainment",
    "events": "Events",
    "finance": "Finance",
    "food_and_drink": "Food & Drink",
    "health_and_fitness": "Health & Fitness",
    "house_and_home": "House & Home",
    "libraries_and_demo": "Libraries & Demo",
    "lifestyle": "Lifestyle",
    "maps_and_navigation": "Maps & Navigation",
    "medical": "Medical",
    "music_and_audio": "Music & Audio",
    "news_and_magazines": "News & Magazines",
    "parenting": "Parenting",
    "personalization": "Personalization",
    "photography": "Photography",
    "productivity": "Productivity",
    "shopping": "Shopping",
    "social": "Social",
    "sports": "Sports",
    "tools": "Tools",
    "travel_and_local": "Travel & Local",
    "video_players": "Video Players & Editors",
    "weather": "Weather",
}

GAME_CATEGORIES = {
    "game_action": "Action",
    "game_adventure": "Adventure",
    "game_arcade": "Arcade",
    "game_board": "Board",
    "game_card": "Card",
    "game_casino": "Casino",
    "game_casual": "Casual",
    "game_educational": "Educational",
    "game_music": "Music",
    "game_puzzle": "Puzzle",
    "game_racing": "Racing",
    "game_role_playing": "Role Playing",
    "game_simulation": "Simulation",
    "game_sports": "Sports",
    "game_strategy": "Strategy",
    "game_trivia": "Trivia",
    "game_word": "Word",
}

# Single-segment URLs that are not category pages.
NON_CATEGORY_SLUGS = {
    "", "app", "game", "apps", "games", "news", "reviews", "howto", "topics",
    "discover", "search", "premium", "pre-register", "apk-signature-verification",
    "apk-download-web-widget", "submit-apk", "about.html", "contact-us.html",
    "cooperation.html", "support", "privacy-policy.html", "copyright-policy.html",
    "terms.html", "eu-amau.html", "game-24h", "app-24h", "game-sales",
    "partner-developers-apps-on-apkpure", "apkpure", "tag", "developer", "editor",
    "url", "report-content.html", "need-update.html", "similar", "versions",
    "download", "how-to", "br", "es", "ru", "ar", "cn", "tw", "in", "id",
    "it", "nl", "jp", "pl", "de", "vn", "fr", "tr", "kr", "ms", "th", "ur",
    "bn", "fa",
}


def fallback_categories():
    """Return the built-in category definitions as a list of dicts."""
    out = []
    for slug, name in APP_CATEGORIES.items():
        out.append({"slug": slug, "name": name, "group": "apps", "url": f"https://apkpure.com/{slug}"})
    for slug, name in GAME_CATEGORIES.items():
        out.append({"slug": slug, "name": name, "group": "games", "url": f"https://apkpure.com/{slug}"})
    return out


def name_for(slug):
    return APP_CATEGORIES.get(slug) or GAME_CATEGORIES.get(slug) or slug.replace("_", " ").replace("-", " ").title()
