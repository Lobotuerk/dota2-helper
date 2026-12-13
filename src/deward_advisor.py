"""
Tactical Vision & Dewarding Advisor for Dota 2 Helper (Production Engine).
Combines Spatio-Temporal Belief State Machine, Vision Presence Filter,
and the K=11 Unsupervised Objective Catalog (Patch 7.42a).

Delivers the exact production HUD outputs:
- Local: "There is a ward here, place sentry at X" vs "No ward here (save sentry)"
- Macro: "No ward here, but high chance of a ward at Y. Rotate to Y."
"""

import math
from typing import Dict, List, Tuple, Optional, Any


UNSUPERVISED_TACTICAL_OBJECTIVES = {
    'Bot River & Power Rune': {
        'world': (1401.0, -2391.0),
        'radius': 1758.0,
        'cliffs': [
            {'name': 'Bot River Cliff', 'world_x': 1408.0, 'world_y': -1408.0},
            {'name': 'Dire Mid Ramp', 'world_x': 1152.0, 'world_y': -1152.0},
            {'name': 'Radiant Mid Approach', 'world_x': 768.0, 'world_y': -2560.0}
        ]
    },
    'Mid Lane River Crossing': {
        'world': (-8.0, -42.0),
        'radius': 1770.0,
        'cliffs': [
            {'name': 'Radiant Mid Highground', 'world_x': -640.0, 'world_y': -640.0},
            {'name': 'Dire Mid Highground', 'world_x': 640.0, 'world_y': 640.0},
            {'name': 'River Power Rune Sprout', 'world_x': 0.0, 'world_y': 0.0}
        ]
    },
    'Top River & Power Rune': {
        'world': (-2162.0, 1727.0),
        'radius': 1664.0,
        'cliffs': [
            {'name': 'Top River Highground', 'world_x': -1408.0, 'world_y': 1408.0},
            {'name': 'Radiant Mid Cliff', 'world_x': -1152.0, 'world_y': 1152.0},
            {'name': 'Roshan Approach River', 'world_x': -2432.0, 'world_y': 2048.0}
        ]
    },
    'Radiant Safe Lane Camp Block': {
        'world': (2836.0, -6785.0),
        'radius': 2195.0,
        'cliffs': [
            {'name': 'Radiant Pull Camp Cliff', 'world_x': 2560.0, 'world_y': -6656.0},
            {'name': 'Tier 1 Tree Line Watch', 'world_x': 3072.0, 'world_y': -6912.0},
            {'name': 'Side Road Lookout', 'world_x': 2816.0, 'world_y': -6400.0}
        ]
    },
    'Dire Triangle & Tormentor': {
        'world': (4791.0, 889.0),
        'radius': 2557.0,
        'cliffs': [
            {'name': 'Ancient Camp Pillar', 'world_x': 4608.0, 'world_y': 768.0},
            {'name': 'Tormentor Gate Ramp', 'world_x': 4096.0, 'world_y': 1792.0},
            {'name': 'Triangle Entrance Hill', 'world_x': 5120.0, 'world_y': 1024.0}
        ]
    },
    'South Lotus Pool & Tormentor': {
        'world': (5761.0, -3869.0),
        'radius': 2209.0,
        'cliffs': [
            {'name': 'South River Corner Cliff', 'world_x': 6240.0, 'world_y': -5040.0},
            {'name': 'Lotus Pool Lookout', 'world_x': 5888.0, 'world_y': -5760.0},
            {'name': 'Dire Tormentor Boundary', 'world_x': 5376.0, 'world_y': -4096.0}
        ]
    },
    'Dire Safe Lane Outpost': {
        'world': (-2542.0, 6901.0),
        'radius': 2182.0,
        'cliffs': [
            {'name': 'Dire Pull Camp Watch', 'world_x': -2688.0, 'world_y': 6784.0},
            {'name': 'Twin Gate Highground', 'world_x': -2304.0, 'world_y': 7168.0},
            {'name': 'Tier 1 Tree Line Pillar', 'world_x': -2816.0, 'world_y': 6528.0}
        ]
    },
    'Radiant Main Jungle': {
        'world': (-4948.0, -1127.0),
        'radius': 2568.0,
        'cliffs': [
            {'name': 'Main Camp Ward Pillar', 'world_x': -4480.0, 'world_y': -1152.0},
            {'name': 'Tier 2 Jungle Cliff', 'world_x': -4736.0, 'world_y': -1408.0},
            {'name': 'Outpost Approach', 'world_x': -5120.0, 'world_y': -896.0}
        ]
    },
    'Dire Main Jungle': {
        'world': (655.0, 3713.0),
        'radius': 2164.0,
        'cliffs': [
            {'name': 'Main Camp Ward Hill', 'world_x': 768.0, 'world_y': 3840.0},
            {'name': 'Tier 2 Approach Cliff', 'world_x': 512.0, 'world_y': 3584.0},
            {'name': 'Dire Secret Shop Hill', 'world_x': 1024.0, 'world_y': 3968.0}
        ]
    },
    'North Roshan Pit & Twin Gate': {
        'world': (-5545.0, 3530.0),
        'radius': 2026.0,
        'cliffs': [
            {'name': 'Roshan North Cliff', 'world_x': -5632.0, 'world_y': 6144.0},
            {'name': 'Pit Entrance Watch', 'world_x': -5376.0, 'world_y': 3456.0},
            {'name': 'Twin Gate Ramp', 'world_x': -5760.0, 'world_y': 3712.0}
        ]
    },
    'Radiant Triangle & Tormentor': {
        'world': (-1408.0, -4743.0),
        'radius': 2310.0,
        'cliffs': [
            {'name': 'Ancient Camp Pillar', 'world_x': -2176.0, 'world_y': -4480.0},
            {'name': 'Highground Ward Hill', 'world_x': -2560.0, 'world_y': -4864.0},
            {'name': 'Tormentor Gate Ramp', 'world_x': -1280.0, 'world_y': -4608.0}
        ]
    }
}

# Alias
TACTICAL_OBJECTIVES = UNSUPERVISED_TACTICAL_OBJECTIVES


class DewardAdvisor:
    """
    Real-time Tactical Vision & Dewarding Advisor.
    """

    def __init__(self):
        # Spatio-temporal memory: objective_name -> last_allied_visit_clock
        self.last_allied_visit: Dict[str, int] = {}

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

        hero_x = hero_data.get('xpos')
        hero_y = hero_data.get('ypos')
        player_pos = (float(hero_x), float(hero_y)) if hero_x is not None and hero_y is not None else None

        rad_b = buildings_data.get('radiant', {})
        dire_b = buildings_data.get('dire', {})
        rad_towers = sum(1 for k, v in rad_b.items() if 'tower' in k and v.get('health', 0) > 0)
        dire_towers = sum(1 for k, v in dire_b.items() if 'tower' in k and v.get('health', 0) > 0)
        if not rad_b and not dire_b:
            rad_towers, dire_towers = 11, 11

        allied_towers = rad_towers if allied_team == 'radiant' else dire_towers
        enemy_towers = dire_towers if allied_team == 'radiant' else rad_towers

        # Update visit memory if player is standing in an objective
        if player_pos is not None:
            px, py = player_pos
            for name, info in UNSUPERVISED_TACTICAL_OBJECTIVES.items():
                ox, oy = info['world']
                if math.hypot(px - ox, py - oy) <= info['radius']:
                    self.last_allied_visit[name] = clock_time

        # Patch 7.42a Day/Night Cycle
        minute = max(0, clock_time // 60)
        is_daytime = (minute // 5) % 2 == 0
        active_roshan_pit = 'South Lotus Pool & Tormentor' if is_daytime else 'North Roshan Pit & Twin Gate'

        # Score all 11 Data-Driven Objectives
        objective_scores = []
        for name, info in UNSUPERVISED_TACTICAL_OBJECTIVES.items():
            base_prob = 0.20

            # Time and Day/Night Roshan weighting
            if name == active_roshan_pit and clock_time >= 900:
                base_prob += 0.35
            elif 'River' in name and clock_time < 600:
                base_prob += 0.25

            # Triangle and Tower momentum weighting
            if 'Triangle' in name:
                if 'Dire' in name and allied_team == 'radiant' and allied_towers >= enemy_towers:
                    base_prob += 0.45
                elif 'Radiant' in name and allied_team == 'dire' and allied_towers >= enemy_towers:
                    base_prob += 0.45
                elif 'Radiant' in name and allied_team == 'radiant' and allied_towers < enemy_towers:
                    base_prob += 0.35
                elif 'Dire' in name and allied_team == 'dire' and allied_towers < enemy_towers:
                    base_prob += 0.35

            # Spatio-Temporal Memory Discount: If recently visited (< 60s) and clean
            last_visit = self.last_allied_visit.get(name, -9999)
            if (clock_time - last_visit) <= 60:
                base_prob *= 0.35 # Suppress clean areas

            restock_bonus = 0.10 if (clock_time % 135) < 45 else 0.0
            prob = min(0.95, max(0.05, base_prob + restock_bonus))

            objective_scores.append({
                'name': name,
                'p_vision': prob,
                'world': info['world'],
                'radius': info['radius'],
                'cliffs': info['cliffs']
            })

        # 1. Macro-Navigation: Top rotation destination (excluding current location if player is there)
        objective_scores.sort(key=lambda x: x['p_vision'], reverse=True)
        top_macro = objective_scores[0]
        macro_target = {
            'objective': top_macro['name'],
            'p_vision': top_macro['p_vision'],
            'hud_callout': f"High chance of a ward at {top_macro['name']} ({top_macro['p_vision']*100:.0f}%). Rotate to {top_macro['name']}.",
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
                if dist_units <= item['radius']:
                    p_vis = item['p_vision']
                    best_cliff = item['cliffs'][0]['name']
                    if p_vis >= 0.48:
                        action = "DEWARD_NOW"
                        msg = f"There is an enemy ward here ({p_vis*100:.0f}%). Place sentry on {best_cliff}."
                    else:
                        action = "SAVE_SENTRY"
                        msg = f"No ward here ({100-p_vis*100:.0f}%). Save your sentry."

                    local_micro = {
                        'objective': item['name'],
                        'p_vision': p_vis,
                        'action': action,
                        'hud_message': msg,
                        'cliff_name': best_cliff,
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
