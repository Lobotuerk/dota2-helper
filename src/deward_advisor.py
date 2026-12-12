"""
Tactical Vision & Dewarding Advisor for Dota 2 Helper.
Implements two production dewarding modes:
1. Macro-Navigation: "Where on the map should I go to deward?" (Global Objective Ranking)
2. Micro-Assistance: "I am currently at X, which exact cliff should I sentry?" (Local Spot Advice)
"""

import math
from typing import Dict, List, Tuple, Optional, Any


# 8 Canonical Strategic Objectives on Patch 7.42a:
# (center_cell_x, center_cell_y, radius_cells, primary_cliff_name, primary_world_x, primary_world_y)
TACTICAL_OBJECTIVES = {
    'Roshan Pit & Twin Gate (North)': {
        'cell': (85.0, 175.0, 22.0),
        'world': (-5504.0, 6016.0),
        'cliffs': [
            {'name': 'Roshan North Cliff', 'world_x': -5632.0, 'world_y': 6144.0},
            {'name': 'Twin Gate Highground', 'world_x': -5248.0, 'world_y': 5888.0}
        ]
    },
    'Dire Triangle & Tormentor': {
        'cell': (162.0, 140.0, 20.0),
        'world': (4352.0, 1536.0),
        'cliffs': [
            {'name': 'Ancient Camp Pillar', 'world_x': 4608.0, 'world_y': 768.0},
            {'name': 'Tormentor Gate Ramp', 'world_x': 4096.0, 'world_y': 1792.0}
        ]
    },
    'Radiant Triangle & Tormentor': {
        'cell': (110.0, 92.0, 20.0),
        'world': (-2304.0, -4608.0),
        'cliffs': [
            {'name': 'Ancient Camp Pillar', 'world_x': -2176.0, 'world_y': -4480.0},
            {'name': 'Highground Ward Hill', 'world_x': -2560.0, 'world_y': -4864.0}
        ]
    },
    'Mid River & Top Power Rune': {
        'cell': (118.0, 138.0, 18.0),
        'world': (-1280.0, 1280.0),
        'cliffs': [
            {'name': 'Top River Highground', 'world_x': -1408.0, 'world_y': 1408.0},
            {'name': 'Radiant Mid Cliff', 'world_x': -1152.0, 'world_y': 1152.0}
        ]
    },
    'Mid River & Bot Power Rune': {
        'cell': (138.0, 118.0, 18.0),
        'world': (1280.0, -1280.0),
        'cliffs': [
            {'name': 'Bot River Cliff', 'world_x': 1408.0, 'world_y': -1408.0},
            {'name': 'Dire Mid Ramp', 'world_x': 1152.0, 'world_y': -1152.0}
        ]
    },
    'Dire Main Jungle (East)': {
        'cell': (148.0, 160.0, 22.0),
        'world': (2560.0, 4096.0),
        'cliffs': [
            {'name': 'Main Camp Ward Hill', 'world_x': 2688.0, 'world_y': 4224.0},
            {'name': 'Tier 2 Approach Cliff', 'world_x': 2304.0, 'world_y': 3840.0}
        ]
    },
    'Radiant Main Jungle (West)': {
        'cell': (92.0, 118.0, 22.0),
        'world': (-4608.0, -1280.0),
        'cliffs': [
            {'name': 'Main Camp Ward Pillar', 'world_x': -4480.0, 'world_y': -1152.0},
            {'name': 'Tier 2 Jungle Cliff', 'world_x': -4736.0, 'world_y': -1408.0}
        ]
    },
    'Lotus Pool & Tormentor (South)': {
        'cell': (175.0, 85.0, 22.0),
        'world': (6016.0, -5504.0),
        'cliffs': [
            {'name': 'South River Corner Cliff', 'world_x': 6240.0, 'world_y': -5040.0},
            {'name': 'Lotus Pool Lookout', 'world_x': 5888.0, 'world_y': -5760.0}
        ]
    }
}


class DewardAdvisor:
    """
    Real-time Tactical Vision & Dewarding Advisor.
    """

    def __init__(self):
        pass

    def evaluate_gsi_payload(self, gsi_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Processes a live GSI JSON payload and extracts both Macro and Micro advice.
        """
        map_data = gsi_data.get('map', {})
        player_data = gsi_data.get('player', {})
        hero_data = gsi_data.get('hero', {})
        buildings_data = gsi_data.get('buildings', {})

        clock_time = int(map_data.get('clock_time', 0))
        allied_team = player_data.get('team_name', 'radiant').lower()
        if allied_team not in ['radiant', 'dire']:
            allied_team = 'radiant'

        # Check player hero location
        hero_x = hero_data.get('xpos')
        hero_y = hero_data.get('ypos')
        player_pos = (float(hero_x), float(hero_y)) if hero_x is not None and hero_y is not None else None

        # Count living towers
        rad_b = buildings_data.get('radiant', {})
        dire_b = buildings_data.get('dire', {})
        rad_towers = sum(1 for k, v in rad_b.items() if 'tower' in k and v.get('health', 0) > 0)
        dire_towers = sum(1 for k, v in dire_b.items() if 'tower' in k and v.get('health', 0) > 0)
        if not rad_b and not dire_b:
            rad_towers = 11
            dire_towers = 11

        allied_towers = rad_towers if allied_team == 'radiant' else dire_towers
        enemy_towers = dire_towers if allied_team == 'radiant' else rad_towers

        # Patch 7.42a Day/Night Cycle
        minute = max(0, clock_time // 60)
        is_daytime = (minute // 5) % 2 == 0
        active_roshan_pit = 'Lotus Pool & Tormentor (South)' if is_daytime else 'Roshan Pit & Twin Gate (North)'

        # Calculate P(Vision) for all 8 objectives
        objective_scores = []
        for name, info in TACTICAL_OBJECTIVES.items():
            base_prob = 0.20

            # Time and Day/Night Roshan weighting
            if name == active_roshan_pit and clock_time >= 900:
                base_prob += 0.35
            elif 'River' in name and clock_time < 600:
                base_prob += 0.25

            # Triangle and Tower momentum weighting
            if 'Triangle' in name:
                if 'Dire' in name and allied_team == 'radiant' and allied_towers >= enemy_towers:
                    base_prob += 0.45 # Invading Dire Triangle
                elif 'Radiant' in name and allied_team == 'dire' and allied_towers >= enemy_towers:
                    base_prob += 0.45 # Invading Radiant Triangle
                elif 'Radiant' in name and allied_team == 'radiant' and allied_towers < enemy_towers:
                    base_prob += 0.35 # Defending own Triangle
                elif 'Dire' in name and allied_team == 'dire' and allied_towers < enemy_towers:
                    base_prob += 0.35 # Defending own Triangle

            # Ward restock burst timing (every 135s)
            restock_bonus = 0.10 if (clock_time % 135) < 45 else 0.0
            prob = min(0.95, max(0.05, base_prob + restock_bonus))

            objective_scores.append({
                'name': name,
                'p_vision': prob,
                'world': info['world'],
                'cliffs': info['cliffs']
            })

        # 1. Macro-Navigation: Top rotation destination
        objective_scores.sort(key=lambda x: x['p_vision'], reverse=True)
        top_macro = objective_scores[0]
        macro_target = {
            'objective': top_macro['name'],
            'p_vision': top_macro['p_vision'],
            'hud_callout': f"Target: {top_macro['name']} ({top_macro['p_vision']*100:.0f}% Vision)",
            'primary_cliff': top_macro['cliffs'][0]['name'],
            'primary_coords': (top_macro['cliffs'][0]['world_x'], top_macro['cliffs'][0]['world_y'])
        }

        # 2. Micro-Assistance: Check if hero is standing in/near any objective
        local_micro = None
        if player_pos is not None:
            px, py = player_pos
            for item in objective_scores:
                ox, oy = item['world']
                dist_units = math.hypot(px - ox, py - oy)
                if dist_units <= 2500.0:
                    p_vis = item['p_vision']
                    if p_vis >= 0.50:
                        action = "DEWARD_NOW"
                        msg = f"DEWARD ALERT ({p_vis*100:.0f}% Vision): Plant on {item['cliffs'][0]['name']}"
                    else:
                        action = "SAVE_SENTRY"
                        msg = f"Vision unlikely ({p_vis*100:.0f}%). Save your sentry."

                    local_micro = {
                        'objective': item['name'],
                        'p_vision': p_vis,
                        'action': action,
                        'hud_message': msg,
                        'cliff_name': item['cliffs'][0]['name'],
                        'cliff_coords': (item['cliffs'][0]['world_x'], item['cliffs'][0]['world_y']),
                        'distance_units': dist_units
                    }
                    break

        return {
            'clock_time': clock_time,
            'allied_team': allied_team,
            'macro_target': macro_target,
            'local_micro': local_micro
        }
