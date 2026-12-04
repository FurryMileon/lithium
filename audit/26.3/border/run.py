#!/usr/bin/env python3
"""Frozen, command-only 26.3 border and chunk-gate differential. Requires a NEW directory name per run."""
import argparse
import pathlib
import queue
import re
import subprocess
import threading
import time

p = argparse.ArgumentParser()
p.add_argument('run')
p.add_argument('--mod', type=pathlib.Path)
args = p.parse_args()
root = pathlib.Path(__file__).resolve().parent
work = root / args.run
work.mkdir()
(work / 'eula.txt').write_text('eula=true\n')
(work / 'server.properties').write_text('''server-ip=127.0.0.1
server-port=0
online-mode=false
enable-query=false
enable-rcon=false
max-tick-time=-1
pause-when-empty-seconds=-1
spawn-protection=0
level-seed=314159
level-type=minecraft:flat
generator-settings={"biome":"minecraft:plains","layers":[{"block":"minecraft:bedrock","height":1}]}
generate-structures=false
view-distance=2
simulation-distance=3
''')
server = root / 'server-26.3.jar'
cmd = ['java', '-XX:ActiveProcessorCount=2', '-Xms128m', '-Xmx680m']
if args.mod:
    mods = work / 'mods'; mods.mkdir(); (mods / 'lithium.jar').symlink_to(args.mod.resolve())
    (work / 'server.jar').symlink_to(server)
    (work / 'fabric-server-launcher.properties').write_text('serverJar=server.jar\n')
    cmd += ['-cp', str(root / 'fabric-libs/*'), 'net.fabricmc.loader.impl.launch.server.FabricServerLauncher']
else:
    cmd += ['-jar', str(server)]
proc = subprocess.Popen(cmd + ['nogui'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        cwd=work, text=True, bufsize=1)
lines = queue.Queue()
log = (work / 'console.log').open('w', buffering=1)
script = (work / 'commands.txt').open('w', buffering=1)

def consume():
    for line in proc.stdout:
        log.write(line); lines.put(line.rstrip())
    lines.put(None)
threading.Thread(target=consume, daemon=True).start()

def until(marker, timeout=90):
    buf = []
    while True:
        line = lines.get(timeout=timeout)
        if line is None: raise RuntimeError(f'server exit before {marker!r}: {buf[-8:]}')
        buf.append(line)
        if marker in line: return buf

seq = 0

def commands(*texts):
    global seq
    seq += 1
    marker = f'BARRIER_{seq}_END'
    for text in (*texts, f'say {marker}'):
        script.write(text + '\n'); proc.stdin.write(text + '\n')
    proc.stdin.flush()
    result = until(marker)
    if any('Unknown or incomplete' in s or 'Incorrect argument' in s or '<--[HERE]' in s for s in result):
        raise ValueError('\n'.join(result))
    return result

def clock():
    result = commands('time query gametime')
    return int(next(re.search(r'The game time is (\d+)', s)[1] for s in result if 'The game time is' in s))

def step(n):
    target = clock() + n
    commands(f'tick step {n}')
    time.sleep(n * 0.051)
    for _ in range(80):
        current = clock()
        if current == target: return
        if current > target: raise AssertionError((current, target))
        time.sleep(0.06)
    raise RuntimeError(f'did not reach {target}')

def scenario(mode, z):
    # The x coordinates are in chunks 256, 257, 258; z chosen far from spawn and away from a chunk seam.
    zs = [z-2, z+2, z-1]  # H first, A first, nonsleeping H (has positive cooldown when excluded)
    mark = lambda phase: commands(f'say {mode}_{phase}')
    mark('SETUP')
    commands(f'forceload add 4096 {z}', f'forceload add 4128 {z}', f'worldborder center 4124.0 {z}.0', 'worldborder set 10000')
    step(8)
    def snap(phase):
        mark(phase)
        texts = [f'data get block {x} 80 {z} TransferCooldown' for x in (4127,4128)]
        for row in zs:
            texts += [f'data get block 4127 80 {row}', f'data get block 4128 80 {row}', f'data get block 4128 79 {row} Items']
        got = commands(*texts)
        print(mode, phase, [(s.split('System chat: ')[-1]) for s in got if 'block data:' in s], flush=True)
    layout = [f'setblock {x} 80 {z} hopper{{TransferCooldown:220}}' for x in (4127,4128)]
    for i, row in enumerate(zs):
        if i != 2: layout.append(f'setblock 4128 81 {row} redstone_block')
        layout.append(f'setblock 4128 79 {row} barrel')
        a = f'setblock 4127 80 {row} hopper[facing=east]{{TransferCooldown:45,Items:[{{Slot:0b,id:"minecraft:stone",count:1}}]}}'
        h = f'setblock 4128 80 {row} hopper[facing=down]' + ('{TransferCooldown:16}' if i==2 else '')
        layout += [a,h] if i==1 else [h,a]
    commands(*layout)
    step(11); snap('ELIGIBLE')
    for row in zs[:2]:
        if not any('LOCKED_OK' in s for s in commands(f'execute if block 4128 80 {row} hopper[enabled=false] run say LOCKED_OK')): raise AssertionError('not locked')
    if mode=='worldborder': commands('worldborder set 8')
    else: commands(f'forceload remove 4128 {z}')
    step(33); snap('BEFORE')
    step(1); snap('TRANSFER')
    step(3); snap('STILL_EXCLUDED')
    # No extra BE pass from these commands. Unlock then read outputs on eligible steps 7 and 8.
    commands(*(f'setblock 4128 81 {row} air' for row in zs[:2]))
    if mode=='worldborder': commands('worldborder set 10000')
    else: commands(f'forceload add 4128 {z}')
    step(7); snap('RESUME_7'); step(1); snap('RESUME_8')
    commands(f'forceload remove 4096 {z}', f'forceload remove 4128 {z}')

try:
    until('Done (')
    commands('tick freeze', 'list')
    scenario('worldborder', 4100)
    scenario('ticket', 5092)
finally:
    if proc.poll() is None:
        proc.stdin.write('stop\n'); proc.stdin.flush(); proc.wait(timeout=55)
