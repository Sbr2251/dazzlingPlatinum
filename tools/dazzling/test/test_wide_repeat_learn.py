#!/usr/bin/env python3
"""Stress the wide move picker, including restoration mid-trainer battle.

Run after a full native build (including message archives):
  python3 tools/dazzling/test/test_wide_repeat_learn.py build_macos --out /tmp/repeat
The built-in fixture is imported into a temporary save. Never uses admin win.
"""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from repro_lib import ReproSession

# Peck beats Wonder Guard. With the trainer bonus this yields exactly enough
# EXP for Lv.12, where Butterfree has three moves at the same level. Keep
# another opponent in reserve so we have to resume a real fight afterwards.
BATTLE = {
    'cmd': 'start_battle', 'battle_type': 'trainer', 'seed': 7, 'text_speed': 'fast',
    'player': [{'species': 'SPECIES_BUTTERFREE', 'level': 11, 'ivs': [31] * 6,
                'moves': ['MOVE_CUT', 'MOVE_SCRATCH', 'MOVE_FIRE_BLAST', 'MOVE_PECK']}],
    'opponent': [{'species': 'SPECIES_SHEDINJA', 'level': 20, 'moves': ['MOVE_SPLASH'], 'ivs': [0] * 6},
                 {'species': 'SPECIES_MAGIKARP', 'level': 3, 'moves': ['MOVE_SPLASH']}],
}


def run(s):
    def command(request):
        reply = s.cmd(request)
        assert reply.get('ok'), (request, reply)
        return reply

    def press(key, settle=15):
        s.press(key, 4)
        s.step(settle)

    def tap(x, y):
        command({'cmd': 'main_tap', 'x': x, 'y': y})
        s.step(15)

    def layout():
        state = command({'cmd': 'wide_layout'})
        assert state['wide'] and not state['dual_screen'], state
        assert state['scene'] == 'battle' and state['canvas_width'] == 342, state
        return state

    def capture(name):
        s.screenshot(name, png=False)

    command({'cmd': 'import_save', 'path': s.save})
    s.step(250)
    command({'cmd': 'set_flag', 'name': 'FLAG_CONTEST_HALL_VISITED', 'value': True})
    command(BATTLE)
    for _ in range(65):
        s.step(30)
        if (s.state().get('battle') or {}).get('waiting'):
            break
    else:
        raise AssertionError('No trainer battle command prompt')
    s.step(60)
    capture('before')
    press('A', 70)
    press('DOWN')
    press('RIGHT')
    press('A', 70)
    learned = []
    for _ in range(65):
        info = layout()
        battle = s.state().get('battle') or {}
        if info['learn_active']:
            s.step(20)  # settle past the entry debounce before the first key
            assert info['main_touch'] and info['learn_contest_unlocked'], info
            assert not info['learn_review'] and not info['learn_contest'], info
            assert info['learn_slot'] == 0, info
            learned.append(info['learn_move'])
            number = len(learned)
            capture(f'list-{number}')
            if number == 1:
                press('A')  # Cut
                press('A')
                assert layout()['learn_hm_blocked'], 'The HM was not protected'
                capture('blocked')
                press('B')
                tap(35, 100)  # Fire Blast, a long description
                tap(205, 12)
                assert layout()['learn_contest']
                capture('contest')
                tap(35, 100)
                assert layout()['learn_review']
                capture('contest-review')
                tap(45, 155)
                assert not layout()['learn_contest']
                press('B')
            tap(119, 59)  # select slot two, then review and replace it
            tap(119, 59)
            info = layout()
            assert info['learn_slot'] == 1 and info['learn_review'], info
            capture(f'review-{number}')
            tap(150, 156)
            s.step(35)
            assert not layout()['learn_active']
            capture(f'resume-{number}')  # inspect the HP box and platform colours
        elif learned and battle.get('waiting'):
            s.step(35)
            assert layout()['main_touch']
            assert battle['battlers'][1]['species'] == 'SPECIES_MAGIKARP', battle
            assert battle['battlers'][0]['level'] == 12, battle
            capture('next-opponent')
            press('A', 50)
            capture('new-moves')
            break
        else:
            press('A', 69)
    else:
        raise AssertionError('Never resumed command selection after move learning')
    moves = (HERE.parents[2] / 'generated/moves.txt').read_text().splitlines()
    assert [moves[i] for i in learned] == ['MOVE_POISON_POWDER', 'MOVE_STUN_SPORE', 'MOVE_SLEEP_POWDER'], learned
    print('PASS: HM blocked, contest and touch, three consecutive prompts and a new opponent')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build')
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    with ReproSession(build_dir=args.build, save=str(HERE / 'fixtures/fixture_field.sav'),
                      layout='wide', renderer='gpu', resolution_scale=1, cine=False,
                      extra_env={'SIM_BOOT_DIRECT_SAVE': '1', 'SIM_FX_BATTLEHUD': '1',
                                 'SIM_WATCHDOG_SEC': '0', 'SIM_HEADLESS_INTERACTIVE_FX': '1',
                                 'SIM_FX_REMASTER': '0'}, out_dir=args.out) as session:
        run(session)
