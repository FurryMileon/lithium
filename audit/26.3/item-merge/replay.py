#!/usr/bin/env python3
"""Usage: python replay.py vanilla|base|candidate NEW_RUN_NAME. Reports failure on a non-vanilla merge."""
import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / 'live-hopper'))
from probe import Server, VANILLA, digest


def run(mode, path, enable_merging):
    options = {'mixin.experimental': 'true', 'mixin.experimental.entity.block_caching': 'false'} if enable_merging else None
    s = Server(mode, path, lithium_options=options)
    cells = {'case': (2, [36, 20, 18, 8]), 'control': (8, [36, 20, 8]),
             'custom': (5, [64, 20]), 'removed': (11, [12, 12, 20]),
             'filtered': (14, [36, 24, 24, 20, 8])}
    expected = {'case': [64, 0, 18, 0], 'control': [64, 0, 0], 'custom': [64, 20],
                'removed': [0, 24, 20], 'filtered': [64, 24, 24, 0, 0]}
    def summon(name, x, i, count):
        component = ',components:{"minecraft:max_stack_size":99}' if name == 'custom' else ''
        extra = ''
        if name == 'custom':
            extra = 'Age:400s,' if i == 0 else 'Age:5s,PickupDelay:100s,'
        if name == 'filtered' and i == 1:
            extra = 'Owner:[I;0,0,0,7],'
        if name == 'filtered' and i == 2:
            component = ',components:{"minecraft:max_stack_size":32}'
        return (f'summon minecraft:item {x}.5 96 4.5 {{Item:{{id:"minecraft:stone",count:{count}{component}}},'
                f'{extra}NoGravity:1b,Motion:[0.0d,0.0d,0.0d],Tags:["{name}{i}"]}}')
    def counts():
        rows = {}
        for name, (_, amounts) in cells.items():
            commands = []
            for i in range(len(amounts)):
                tag = f'{name}{i}'
                selector = f'@e[type=minecraft:item,tag={tag},limit=1]'
                commands += [f'scoreboard players set {tag} hopper_probe 0',
                             f'execute if entity {selector} store result score {tag} hopper_probe run data get entity {selector} Item.count',
                             f'scoreboard players get {tag} hopper_probe']
            raw = s.send(*commands)
            rows[name] = [int(re.search(fr'{name}{i} has (\d+) \[hopper_probe\]', raw)[1]) for i in range(len(amounts))]
        return rows
    try:
        start = '\n'.join(s.until('For help, type "help"', timeout=120))
        if mode == 'vanilla':
            assert 'Fabric Loader' not in start
        else:
            assert 'Loading Minecraft 26.3 with Fabric Loader 0.19.5' in start and 'Loading 5 mods:' in start
        s.send('tick freeze', 'scoreboard objectives add hopper_probe dummy', 'forceload add 0 0')
        now = s.step(25, s.gametime())
        assert '[Server] LOADED' in s.send('execute if loaded 2 96 4 run say LOADED')
        s.send(*(summon(k, x, 0, amounts[0]) for k, (x, amounts) in cells.items()))
        now = s.step(39, now)
        s.send(*(summon(k, x, i, amounts[i]) for k, (x, amounts) in cells.items() for i in range(1, len(amounts))))
        before = counts()
        assert before == {k: v[1] for k, v in cells.items()}, before
        s.step(1, now)
        after = counts()
        assert after['control'] == [64, 0, 0], ('positive control failed', after)
        assert all(sum(before[k]) == sum(after[k]) for k in cells), ('items lost', before, after)
        metadata = {}
        for field in ('Age', 'PickupDelay'):
            out = s.send(f'data get entity @e[type=item,tag=custom0,limit=1] {field}')
            metadata[field] = int(re.search(r'has the following entity data: (\d+)s', out)[1])
    finally:
        s.close()
    result = {'mode': mode, 'lithium_options': options, 'vanilla_sha256': digest(VANILLA), 'lithium_sha256': s.mod_digest,
              'before': before, 'after': after, 'expected': expected,
              'custom_after': metadata, 'custom_expected': {'Age': 6, 'PickupDelay': 100}}
    print(json.dumps(result, indent=2))
    (path / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    return after == expected and metadata == result['custom_expected']


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=['vanilla', 'base', 'candidate'])
    p.add_argument('name')
    p.add_argument('--enable-merging', action='store_true', help='Enable experimental item merging only, in a fresh Lithium config')
    a = p.parse_args()
    assert Path(a.name).name == a.name
    assert not (a.mode == 'vanilla' and a.enable_merging)
    raise SystemExit(not run(a.mode, Path(__file__).resolve().parent / a.name, a.enable_merging))
