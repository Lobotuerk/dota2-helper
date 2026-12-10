"""
Tests for HeroDatabase.
"""

from src.hero_database import HeroDatabase


def test_hero_database_loading():
    db = HeroDatabase()
    heroes = db.get_all_heroes()
    assert len(heroes) >= 40

    enigma = db.get_hero("npc_dota_hero_enigma")
    assert enigma is not None
    assert enigma["name"] == "Enigma"
    assert len(enigma["abilities"]) >= 1

    # Check Black hole cooldowns
    bh_cd_lvl1 = db.get_ability_cooldown("npc_dota_hero_enigma", "enigma_black_hole", level=1)
    bh_cd_lvl3 = db.get_ability_cooldown("npc_dota_hero_enigma", "enigma_black_hole", level=3)
    assert bh_cd_lvl1 == 200
    assert bh_cd_lvl3 == 160

    # Search
    search_res = db.search_heroes("tide")
    assert len(search_res) >= 1
    assert search_res[0]["name"] == "Tidehunter"

    # Items
    bkb = db.get_item("item_black_king_bar")
    assert bkb is not None
    assert bkb["cooldown"] == 90
