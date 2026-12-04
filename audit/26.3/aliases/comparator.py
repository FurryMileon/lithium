#!/usr/bin/env python3
"""Run from CLI: python3 comparator.py LAUNCHER_DIR OUTPUT_DIR [LITHIUM_JAR].
Creates a new, empty MC 26.3 standalone server; no datapack or client needed.
"""
from pathlib import Path
import os, re, sys, time, subprocess, threading, queue

launcher, out = map(lambda s: Path(s).resolve(), sys.argv[1:3]); out.mkdir()
mod = Path(sys.argv[3]).resolve() if len(sys.argv)>3 else None
vanilla = launcher/'minecraft_server.26.3.jar'
if mod:
    (out/'mods').mkdir(); (out/'mods/lithium.jar').symlink_to(mod)
    (out/'minecraft_server.26.3.jar').symlink_to(vanilla)
    (out/'fabric-server-launcher.properties').write_text('serverJar=minecraft_server.26.3.jar\n')
(out/'eula.txt').write_text('eula=true\n')
(out/'server.properties').write_text('server-ip=127.0.0.1\nserver-port=0\nonline-mode=false\npause-when-empty-seconds=-1\nlevel-seed=1\nlevel-type=minecraft:flat\nview-distance=2\nsimulation-distance=2\nspawn-protection=0\n')
process = subprocess.Popen(['java','-XX:ActiveProcessorCount=2','-Xms256m','-Xmx768m','-jar',str(launcher/'fabric-server-launch.jar' if mod else vanilla),'nogui'],cwd=out, stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,bufsize=1)
lines = queue.Queue(); log = (out/'console.log').open('w', buffering=1)
def reader():
    for line in process.stdout:
        log.write(line); lines.put(line.rstrip())
    lines.put(None)
threading.Thread(target=reader, daemon=True).start()
def cmd(s):
    log.write('> '+s+'\n'); process.stdin.write(s+'\n'); process.stdin.flush()
def until(expr, timeout=30):
    r = re.compile(expr); end=time.monotonic()+timeout
    while True:
        line=lines.get(timeout=max(0.01,end-time.monotonic()))
        if line is None: raise RuntimeError('server exited')
        if 'error occurred trying to execute' in line or 'Unknown or incomplete command' in line or '<--[HERE]' in line:
            raise RuntimeError(line)
        m=r.search(line)
        if m:return m

def gt():
    cmd('time query gametime'); return int(until(r'The game time is (\d+)').group(1))
def step(n):
    t=gt(); cmd(f'tick step {n}')
    while gt()<t+n:time.sleep(.03)
    assert gt()==t+n

def output(z):
    cmd(f'data get block 2 80 {z} OutputSignal'); return int(until(r'has the following block data: (\d+)').group(1))
try:
    until(r'Done \(',180)
    cmd('forceload add 0 0 15 15');cmd('tick freeze');until('frozen')
    if os.environ.get('CONTENTS_PROBE') == '1':
        import contents
        contents.run(cmd,until,step,out)
        sys.exit(0)
    # Furnace input and fuel slots both contain non-smeltable/non-fuel stone. Neither is accessible from below.
    # Comparator faces west through a stone, away from furnace; supportive blocks and all probes stay within one chunk.
    # Slot 2 can never fit in the active hopper's five stacks of dirt. No item is transferred.
    cmd('fill 0 77 0 3 82 15 air');cmd('fill 0 79 0 3 79 15 stone')
    hopperitems=','.join(f'{{Slot:{i}b,id:"minecraft:dirt",count:1}}' for i in range(5))
    lanes=[(2,64,'7',True),(5,3,None,True),(8,64,None,True),(11,64,'7',False)]
    for z,b,m,active in lanes:
        components=',components:{"minecraft:max_stack_size":'+m+'}' if m else ''
        if active:cmd(f'setblock 0 79 {z} hopper[facing=down]{{Items:[{hopperitems}]}}')
        cmd(f'setblock 0 80 {z} furnace{{Items:[{{Slot:0b,id:"minecraft:stone",count:64}},{{Slot:1b,id:"minecraft:stone",count:{b}}},{{Slot:2b,id:"minecraft:stone",count:2{components}}}]}}')
        cmd(f'setblock 2 80 {z} comparator[facing=west]');cmd(f'setblock 1 80 {z} stone')
    step(16)
    before=[output(z) for z,*_ in lanes]
    print('stable:',before,flush=True)
    assert before==[11,6,10,11],before
    for z,*_ in lanes: cmd(f'setblock 1 80 {z} air strict')
    step(4)
    after=[output(z) for z,*_ in lanes]
    print('after silent disconnect:',after,flush=True)
    # Lane 1 is the test. The next three control the disconnect/timer, false pulses and unsolicited updates.
    assert after[1:]==[0,10,11],after
    (out/'observed.txt').write_text(f'stable: {before}\nafter silent disconnect: {after}\n')
    assert after[0]==0, 'scheduled comparator update lost'
finally:
    if process.poll() is None:
        cmd('stop');process.wait(timeout=45)
