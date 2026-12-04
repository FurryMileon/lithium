#!/usr/bin/env python3
"""Usage: python3 probe.py vanilla|base|candidate NEW_RUN_NAME [--compare PATH_TO_VANILLA_RESULT]

Drive standalone Java Edition 26.3 through stdin only. A pushes one iron ingot east
into H, which faces an initially empty barrel B. D (north of H) holds H locked
at noon, then drops to zero during its own BE tick on the first midnight sample.
All six A/D/H registration orders are built while frozen, each in a different
isolated cell in the same force-loaded chunk. No reloads, ticking command
blocks, synthetic callbacks, copied world, non-Lithium mods, plugins or agents.
"""
import argparse
import hashlib
import itertools
import json
import os
from pathlib import Path
import re
import subprocess
import time

HERE = Path(__file__).resolve().parent
LAUNCHER = Path(os.environ.get('MC_LAUNCHER', HERE.parent / 'launcher')).resolve()
VANILLA = LAUNCHER / 'minecraft_server.26.3.jar'
BASE_HASH = os.environ.get('MC_BASE_SHA256')
SEED = 1920418357
ORDERS = [''.join(p) for p in itertools.permutations('ADH')]
ITEM = 'minecraft:iron_ingot'


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


class Server:
    def __init__(self, mode, run, *, lithium_options=None):
        if lithium_options and mode == 'vanilla':
            raise ValueError('Vanilla runs cannot use Lithium options')
        run.mkdir(exist_ok=False)
        self.run = run
        self.n = 0
        self.mode = mode
        self.cmdlog = (run / 'stdin.txt').open('w', buffering=1)
        self.writer = (run / 'console.log').open('w')
        self.reader = (run / 'console.log').open()
        (run / 'eula.txt').write_text('eula=true\n')
        props = ['level-name=world', f'level-seed={SEED}', 'level-type=minecraft:flat',
                 'generator-settings={"biome":"minecraft:plains","layers":[{"block":"minecraft:bedrock","height":1}]}',
                 'generate-structures=false', 'online-mode=false', 'server-ip=127.0.0.1', 'server-port=0',
                 'view-distance=2', 'simulation-distance=2', 'pause-when-empty-seconds=-1', 'enable-rcon=false']
        (run / 'server.properties').write_text('\n'.join(props) + '\n')
        launch = VANILLA
        self.mod_digest = None
        if mode != 'vanilla':
            launch = LAUNCHER / 'fabric-server-launch.jar'
            mod = HERE.parent / f'{mode}.jar'
            self.mod_digest = digest(mod)
            if mode == 'base' and BASE_HASH is not None:
                assert self.mod_digest == BASE_HASH, self.mod_digest
            (run / 'mods').mkdir()
            (run / 'mods' / 'lithium.jar').symlink_to(mod)
            (run / VANILLA.name).symlink_to(VANILLA)
            (run / 'fabric-server-launcher.properties').write_text(f'serverJar={VANILLA.name}\n')
            if lithium_options:
                config = run / 'config'
                config.mkdir()
                (config / 'lithium.properties').write_text(''.join(f'{k}={v}\n' for k, v in lithium_options.items()))
        env = os.environ.copy()
        for name in ('_JAVA_OPTIONS', 'JAVA_TOOL_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
            env.pop(name, None)
        self.process = subprocess.Popen(['java', '-XX:ActiveProcessorCount=2', '-Xms256m', '-Xmx1g',
                                         '-jar', str(launch), 'nogui'], cwd=run, env=env, stdin=subprocess.PIPE,
                                        stdout=self.writer, stderr=subprocess.STDOUT, text=True)

    def until(self, text, timeout=30):
        start = time.monotonic()
        result = []
        while time.monotonic() - start < timeout:
            line = self.reader.readline()
            if line:
                result.append(line.rstrip())
                if text in line:
                    return result
            elif self.process.poll() is not None:
                raise RuntimeError(f'Server exited {self.process.returncode}; see {self.run}/console.log')
            else:
                time.sleep(.01)
        raise TimeoutError(text)

    def send(self, *commands):
        self.n += 1
        marker = f'HOPPER_SYNC_{self.n:05d}'
        commands = [*commands, f'say {marker}']
        text = '\n'.join(commands) + '\n'
        self.cmdlog.write(text)
        self.process.stdin.write(text)
        self.process.stdin.flush()
        out = self.until(f'[Server] {marker}')
        if any('HERE]' in line or 'Unknown or incomplete command' in line for line in out):
            raise AssertionError(out)
        return '\n'.join(out)

    def gametime(self):
        out = self.send('execute store result score Clock hopper_probe run time query gametime',
                        'scoreboard players get Clock hopper_probe')
        return int(re.search(r'Clock has (\d+) \[hopper_probe\]', out)[1])

    def step(self, n, before):
        self.send(f'tick step {n}')
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            now = self.gametime()
            if now == before + n:
                return now
            assert before <= now < before + n, (before, n, now)
            time.sleep(.04)
        raise TimeoutError((before, n))

    def close(self):
        if self.process.poll() is None:
            self.process.stdin.write('stop\n')
            self.cmdlog.write('stop\n')
            self.process.stdin.flush()
            self.process.wait(timeout=45)
        self.process.stdin.close()
        self.reader.close()
        self.writer.close()
        self.cmdlog.close()


def cells():
    for i, order in enumerate(ORDERS):
        x, z = 2 + 7 * (i % 2), 3 + 4 * (i // 2)
        yield order, {name: f'{x + dx} 96 {z + dz}' for name, dx, dz in
                      [('A', -1, 0), ('D', 0, -1), ('H', 0, 0), ('B', 1, 0)]}


def items(raw):
    if raw == '[]':
        return []
    stacks = re.findall(r'\{([^{}]+)\}', raw)
    assert stacks, raw
    return [{'id': re.search(r'id: "(.*?)"', stack)[1],
             'count': int(re.search(r'count: (\d+)', stack)[1]),
             'slot': int(re.search(r'Slot: (\d+)b', stack)[1])} for stack in stacks]


def observe(server, expected_power, expected_locked):
    commands = []
    for order, pos in cells():
        commands.extend(f'data get block {pos[key]} Items' for key in 'AHB')
        commands.extend([f'data get block {pos["H"]} TransferCooldown',
                         f'execute if block {pos["D"]} daylight_detector[power={expected_power}] run say POWER_{order}',
                         f'execute if block {pos["H"]} hopper[enabled={str(not expected_locked).lower()}] run say STATE_{order}'])
    out = server.send(*commands)
    data = {}
    for order, pos in cells():
        assert f'[Server] POWER_{order}' in out and f'[Server] STATE_{order}' in out, out
        row = {}
        for key in 'AHB':
            p = pos[key].replace(' ', ', ')
            raw = re.search(re.escape(p) + r' has the following block data: (\[[^\n]*\])', out)[1]
            row[key] = items(raw)
        p = pos['H'].replace(' ', ', ')
        row['cooldown_aux'] = int(re.search(re.escape(p) + r' has the following block data: (-?\d+)\b', out)[1])
        row['power'] = expected_power
        row['locked'] = expected_locked
        data[order] = row
    return data


def probe(s):
    bootstrap = '\n'.join(s.until('For help, type "help"', timeout=120))
    assert ('Fabric Loader' in bootstrap) == (s.mode != 'vanilla')
    if s.mode != 'vanilla':
        assert 'Loading Minecraft 26.3 with Fabric Loader 0.19.5' in bootstrap
        assert 'Loading 5 mods:' in bootstrap and '0 override(s) found' in bootstrap
    s.send('tick freeze', 'scoreboard objectives add hopper_probe dummy', 'forceload add 0 0',
           'time pause', 'weather clear', 'time set 6000')
    now = s.gametime()
    now = s.step(25, now)
    assert '[Server] LOADED' in s.send('execute if loaded 2 96 3 run say LOADED')
    setup = []
    for order, pos in cells():
        # Before the tickers exist, cap the hopper inputs, support D, install B.
        for key in 'AH':
            setup.append(f'setblock {pos[key].replace(" 96 ", " 97 ")} stone')
        setup += [f'setblock {pos["D"].replace(" 96 ", " 95 ")} stone', f'setblock {pos["B"]} barrel']
        states = {'D': 'daylight_detector', 'A': 'hopper[facing=east]', 'H': 'hopper[facing=east]'}
        setup += [f'setblock {pos[key]} {states[key]}' for key in order]
    placed = s.send(*setup)
    assert placed.count('Changed the block at') == len(setup), placed
    now = s.step(40 + (19 - now) % 20, now)
    assert now % 20 == 19
    warm = observe(s, 15, True)
    assert all(not row[k] for row in warm.values() for k in 'AHB')
    s.send(*(f'item replace block {p["A"]} container.0 with {ITEM} 1' for _, p in cells()), 'time set 18000')
    samples = {-1: observe(s, 15, True)}
    one = [{'id': ITEM, 'count': 1, 'slot': 0}]
    for row in samples[-1].values():
        assert row['A'] == one and not row['H'] and not row['B'], row
    for t in range(9):
        now = s.step(1, now)
        samples[t] = observe(s, 0, False)
        for row in samples[t].values():
            assert not row['A'] and row['B'] + row['H'] == one, row
            if t == 0:
                assert row['H'] == one and not row['B'], row
    first = {order: next(t for t in range(9) if samples[t][order]['B']) for order in ORDERS}
    if s.mode == 'vanilla':
        assert set(first.values()) == {7}, first
    return {'mode': s.mode, 'seed': SEED, 'vanilla_sha256': digest(VANILLA), 'lithium_sha256': s.mod_digest,
            'T_gametime': now - 8, 'positions': dict(cells()), 'first_in_barrel': first,
            'empty_locked_setup': warm, 'samples': samples}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=['vanilla', 'base', 'candidate'])
    p.add_argument('name', help='new directory name under live-hopper')
    p.add_argument('--compare', type=Path, help='vanilla result.json; return 1 on an inventory difference')
    args = p.parse_args()
    assert Path(args.name).name == args.name
    run = HERE / args.name
    s = Server(args.mode, run)
    try:
        result = probe(s)
    finally:
        s.close()
    (run / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(run, 'first barrel ticks:', result['first_in_barrel'], flush=True)
    if args.compare:
        vanilla = json.loads(args.compare.read_text())
        assert vanilla['mode'] == 'vanilla' and vanilla['vanilla_sha256'] == result['vanilla_sha256']
        delta = []
        for t, cells_at_t in result['samples'].items():
            for order, row in cells_at_t.items():
                for name in ('A', 'H', 'B', 'power', 'locked'):
                    expected = vanilla['samples'][str(t)][order][name]
                    if row[name] != expected:
                        delta.append({'t': t, 'registration': order, 'field': name, 'vanilla': expected, 'actual': row[name]})
        (run / 'inventory-diff.json').write_text(json.dumps(delta, indent=2) + '\n')
        print(f'{len(delta)} inventory/state differences (cooldown deliberately excluded)')
        return bool(delta)
    return False


if __name__ == '__main__':
    raise SystemExit(main())
