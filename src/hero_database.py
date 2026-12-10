"""
Hero and Ability Database for Dota 2 Helper.
Loads hero roster and major spell cooldowns.
"""

import json
import logging
import os
from typing import Dict, List, Optional, Any

logger = logging.getLogger("Dota2Helper.HeroDB")

DATA_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "heroes.json")


class HeroDatabase:
    """Manages hero metadata, spells, cooldowns, and items."""

    def __init__(self, data_file: str = DATA_PATH):
        self.data_file = data_file
        self.heroes: Dict[str, Dict[str, Any]] = {}
        self.items: Dict[str, Dict[str, Any]] = {}
        self._load_data()

    def _load_data(self) -> None:
        if not os.path.exists(self.data_file):
            logger.warning(f"Hero data file not found: {self.data_file}")
            return

        try:
            with open(self.data_file, "r", encoding="utf-8") as f:
                data = json.load(f)

            for hero in data.get("heroes", []):
                self.heroes[hero["id"]] = hero

            for item in data.get("items", []):
                self.items[item["id"]] = item

            logger.info(f"Loaded {len(self.heroes)} heroes and {len(self.items)} items into HeroDB")
        except Exception as e:
            logger.error(f"Error loading hero database: {e}")

    def get_hero(self, hero_id: str) -> Optional[Dict[str, Any]]:
        """Get hero definition by ID (e.g. 'npc_dota_hero_enigma')."""
        return self.heroes.get(hero_id)

    def get_all_heroes(self) -> List[Dict[str, Any]]:
        """Get list of all heroes sorted alphabetically by display name."""
        return sorted(self.heroes.values(), key=lambda h: h["name"])

    def search_heroes(self, query: str) -> List[Dict[str, Any]]:
        """Search heroes by partial name match."""
        q = query.lower().strip()
        if not q:
            return self.get_all_heroes()
        return [
            h for h in self.heroes.values()
            if q in h["name"].lower() or q in h["id"].lower()
        ]

    def get_hero_spells(self, hero_id: str) -> List[Dict[str, Any]]:
        """Return list of trackable spells for a hero."""
        hero = self.get_hero(hero_id)
        if not hero:
            return []
        return hero.get("abilities", [])

    def get_ability_cooldown(self, hero_id: str, ability_id: str, level: int = 3) -> int:
        """Get base cooldown for an ability at a specific level (1-indexed)."""
        hero = self.get_hero(hero_id)
        if not hero:
            return 100

        for ab in hero.get("abilities", []):
            if ab["id"] == ability_id:
                cds = ab.get("cooldowns", [])
                idx = max(0, min(len(cds) - 1, level - 1))
                return cds[idx] if cds else ab.get("default_cooldown", 100)

        return 100

    def get_item(self, item_id: str) -> Optional[Dict[str, Any]]:
        """Get item definition (e.g. 'item_black_king_bar', 'buyback')."""
        return self.items.get(item_id)
