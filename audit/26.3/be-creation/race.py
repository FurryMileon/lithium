#!/usr/bin/env python3
"""Run the stock-26.3 hopper contest in a NEW world, with no debugger or mods."""
import argparse
import hashlib
from pathlib import Path
import queue
import socket
import subprocess
import tempfile
import threading
import time

root = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('mode', choices=['piston', 'direct'])
args = parser.parse_args()
jar = root / 'vanilla.jar'
with jar.open('rb') as f:
    if hashlib.file_digest(f, 'sha1').hexdigest() != '33680f5f2ac32864d6d7cf5e56a705fdb3e05f4c':
        raise ValueError('Not the original Minecraft 26.3 server bundle')
work = Path(tempfile.mkdtemp(prefix=f'{args.mode}-', dir=root))
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
(work / 'eula.txt').write_text('eula=true\n')
(work / 'server.properties').write_text(f'''server-ip=127.0.0.1
server-port={port}
online-mode=false
level-seed=314159
generate-structures=false
view-distance=2
simulation-distance=3
spawn-protection=0
max-tick-time=-1
pause-when-empty-seconds=-1
''')
q = queue.Queue()
logpath = work / 'console.log'
proc = subprocess.Popen(['java', '-XX:ActiveProcessorCount=2', '-Xms128m', '-Xmx650m', '-jar', str(jar), 'nogui'], cwd=work, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
def collect():
    with logpath.open('w') as f:
        for line in proc.stdout:
            f.write(line); f.flush(); q.put(line)
    q.put(None)
thread = threading.Thread(target=collect, daemon=True); thread.start()
def command(cmd):
    proc.stdin.write(cmd.rstrip()+'\n'); proc.stdin.flush()
def expect(pattern, timeout=20):
    until = time.monotonic() + timeout
    while True:
        rem = until - time.monotonic()
        if rem <= 0: raise TimeoutError(pattern)
        try: line = q.get(timeout=rem)
        except queue.Empty: raise TimeoutError(pattern) from None
        if line is None: raise RuntimeError(f'Server exited; see {logpath}')
        if pattern in line: return line.rstrip()
try:
    expect('Done (', 90); command('tick freeze'); expect('game is frozen')
    command('forceload add 0 0'); expect('to be force loaded')
    for _ in range(40):
        command('execute if loaded 2 70 2 run say probe-ready')
        try: expect('probe-ready', .3); break
        except TimeoutError: pass
    else: raise TimeoutError('probe chunk is not loaded')
    command((root/'piston-setup.commands').read_text())
    command('setblock '+('8' if args.mode == 'piston' else '11')+' 79 11 redstone_block')
    command('tick sprint 10'); expect('Sprint completed')
    winner, loser = (12,11) if args.mode=='piston' else (11,12)
    for x in (11,12):
        command(f'data get block {x} 82 11 Items'); print(expect(f'{x}, 82, 11 has the following block data:'))
    command(f'execute if block {loser} 82 11 hopper unless data block {loser} 82 11 Items[0] if items block {winner} 82 11 container.0 diamond run say probe-PASS')
    expect('probe-PASS',3); print(f'PASS {args.mode}: x={winner} won; {logpath}')
finally:
    if proc.poll() is None:
        command('stop'); proc.wait(timeout=45)
    thread.join(timeout=3)
