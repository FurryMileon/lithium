#!/usr/bin/env python3
"""Combine genuine entity-contact push with a same-tick BE daylight unlock.
Usage: python3 intersection.py vanilla|base|candidate|clock-reference NEW_DIR
W is a native witness, present only in two duplicate ADH cells: it pulls from
A *before* A's own BE tick, revealing what the prior entity phase left in A.
"""
import argparse
import json
import re
from probe import Server, HERE, VANILLA, digest, ORDERS, items

IRON = 'minecraft:iron_ingot'
DIRT = 'minecraft:dirt'


def cells():
    conditions = [(o, hit, False) for o in ORDERS for hit in (False, True)]
    conditions += [('ADH', hit, True) for hit in (False, True)]
    for i, (order, hit, witness) in enumerate(conditions):
        x, z = 2 + i % 3 * 5, 2 + i // 3 * 3
        pos = {'A': f'{x - 1} 96 {z}', 'D': f'{x} 96 {z - 1}', 'H': f'{x} 96 {z}', 'B': f'{x + 1} 96 {z}'}
        if witness:
            pos['W'] = f'{x - 1} 95 {z}'
        key = ('witness-' if witness else '') + order + ('-contact' if hit else '-control')
        yield key, order, hit, pos


def snap(s, power, locked):
    cmds = []
    for key, _, _, p in cells():
        cmds += [f'data get block {c}' for name, c in p.items() if name != 'D']
        cmds.append(f'execute if block {p["D"]} daylight_detector[power={power}] if block {p["H"]} hopper[enabled={str(not locked).lower()}] run say PHASE_{key}')
    out = s.send(*cmds)
    rows = {}
    for key, _, _, p in cells():
        assert f'[Server] PHASE_{key}' in out, key
        row = rows[key] = {'H_locked': locked, 'D_power': power}
        for name, c in p.items():
            if name == 'D':
                continue
            nbt = re.search('System chat: ' + c.replace(' ', ', ') + r' has the following block data: (\{[^\n]*\})', out)[1]
            row[name] = items(re.search(r'Items: (\[[^]]*\])', nbt)[1])
            if name != 'B':
                row[name + '_cooldown_aux'] = int(re.search(r'TransferCooldown: (-?\d+)', nbt)[1])
    return rows


def ids(row, name):
    return [stack['id'] for stack in row[name] for _ in range(stack['count'])]


def run(s, expected_overrides=0):
    boot = '\n'.join(s.until('For help, type "help"', timeout=120))
    assert ('Fabric Loader' in boot) == (s.mode != 'vanilla')
    if s.mode != 'vanilla':
        assert 'Loading Minecraft 26.3 with Fabric Loader 0.19.5' in boot and 'Loading 5 mods:' in boot and f' {expected_overrides} override(s) found' in boot
    s.send('tick freeze', 'scoreboard objectives add hopper_probe dummy', 'forceload add 0 0', 'time pause', 'weather clear', 'time set 6000')
    now = s.step(25, s.gametime())
    assert '[Server] LOADED' in s.send('execute if loaded 2 96 3 run say LOADED')
    setup = []
    for _, order, _, pos in cells():
        setup += [f'setblock {pos["H"].replace(" 96 ", " 97 ")} stone', f'setblock {pos["D"].replace(" 96 ", " 95 ")} stone', f'setblock {pos["B"]} barrel']
        if 'W' in pos:
            setup.append(f'setblock {pos["W"]} hopper[facing=down]')
        setup.extend(f'setblock {pos[k]} ' + ('daylight_detector' if k == 'D' else 'hopper[facing=east]') for k in order)
    assert s.send(*setup).count('Changed the block at') == len(setup)
    now = s.step(40 + (19 - now) % 20, now)
    empty = snap(s, 15, True)
    for key, _, _, pos in cells():
        assert all(not empty[key][k] for k in pos if k != 'D')
    trigger = []
    for key, _, hit, pos in cells():
        trigger.append(f'item replace block {pos["A"]} container.0 with {IRON} 1')
        if hit:
            x, y, z = map(int, pos['A'].split())
            trigger.append(f'summon item {x+.5} {y+.72} {z+.5} {{Tags:["{key}"],Item:{{id:"{DIRT}",count:1}},Motion:[0.0d,-0.05d,0.0d]}}')
    s.send(*trigger, 'time set 18000')
    samples = {-1: snap(s, 15, True)}
    for key, _, _, p in cells():
        row = samples[-1][key]
        assert ids(row,'A') == [IRON] and all(not row[k] for k in p if k not in ('D','A'))
    for t in range(9):
        now = s.step(1, now)
        samples[t] = snap(s, 0, False)
    for key, _, hit, p in cells():
        row = samples[0][key]
        if 'W' in p:
            # W was created before A and sits directly underneath; its extraction
            # target is the container A, not free item entities. Control W takes
            # A's original iron. Contact W instead takes the NEW dirt, while H
            # contains the iron: the contact push was already over when W ticked.
            assert ids(row,'W') == [DIRT if hit else IRON] and ids(row,'H') == ([IRON] if hit else []), (key,row)
        else:
            assert ids(row,'H') == [IRON] and not row['B']
            assert ids(row,'A') == ([DIRT] if hit else []) and row['A_cooldown_aux'] == (7 if hit else 8), (key,row)
    first = {key: next(t for t in range(9) if IRON in ids(samples[t][key], 'B')) for key, _, _, p in cells() if 'W' not in p}
    return {'mode': s.mode, 'vanilla_sha256': digest(VANILLA), 'lithium_sha256': s.mod_digest, 'T_gametime': now-8, 'positions': {key:p for key,_,_,p in cells()}, 'first_iron_in_barrel': first, 'empty_locked': empty, 'samples': samples}


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('mode', choices=['vanilla','base','candidate','clock-reference'])
    args.add_argument('name')
    a = args.parse_args()
    assert '/' not in a.name
    s = Server(a.mode, HERE / a.name)
    try:
        result = run(s)
        (s.run / 'intersection.json').write_text(json.dumps(result, indent=2) + '\n')
        print(result['mode'], result['lithium_sha256'], result['first_iron_in_barrel'])
        for name in ['witness-ADH-contact','witness-ADH-control']:
            print(name, result['samples'][0][name])
    finally:
        s.close()


if __name__ == '__main__':
    main()
