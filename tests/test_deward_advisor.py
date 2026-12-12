"""
Unit tests for Tactical Vision & Dewarding Advisor in Dota 2 Helper.
"""

import pytest
from src.deward_advisor import DewardAdvisor, TACTICAL_OBJECTIVES


def test_deward_advisor_macro_navigation():
    advisor = DewardAdvisor()

    # Synthetic GSI payload at minute 15 with Radiant ahead
    gsi_data = {
        'map': {'clock_time': 900},
        'player': {'team_name': 'radiant'},
        'hero': {'xpos': None, 'ypos': None}, # in base
        'buildings': {
            'radiant': {'goodguys_tower1_mid': {'health': 1800}},
            'dire': {'badguys_tower1_mid': {'health': 0}}
        }
    }

    advice = advisor.evaluate_gsi_payload(gsi_data)
    assert 'macro_target' in advice
    macro = advice['macro_target']
    assert macro['objective'] is not None
    assert 'p_vision' in macro
    assert 'primary_cliff' in macro
    assert advice['local_micro'] is None # player not near any objective


def test_deward_advisor_micro_assistance():
    advisor = DewardAdvisor()

    # Player standing inside Dire Triangle (4352, 1536)
    gsi_data = {
        'map': {'clock_time': 900},
        'player': {'team_name': 'radiant'},
        'hero': {'xpos': 4352.0, 'ypos': 1536.0},
        'buildings': {
            'radiant': {'goodguys_tower1_mid': {'health': 1800}},
            'dire': {'badguys_tower1_mid': {'health': 0}}
        }
    }

    advice = advisor.evaluate_gsi_payload(gsi_data)
    assert advice['local_micro'] is not None
    micro = advice['local_micro']
    assert micro['objective'] == 'Dire Triangle & Tormentor'
    assert micro['action'] in ['DEWARD_NOW', 'SAVE_SENTRY']
    assert 'cliff_name' in micro
    assert 'cliff_coords' in micro
