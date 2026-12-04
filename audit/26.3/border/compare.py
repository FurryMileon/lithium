#!/usr/bin/env python3
"""Compare all observed native border/ticket snapshots; ignore only SNBT compound key order."""
import argparse
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent
PHASE = re.compile(r'\[Server\] (worldborder|ticket)_(ELIGIBLE|BEFORE|TRANSFER|STILL_EXCLUDED|RESUME_7|RESUME_8)$')
DATA = re.compile(r'System chat: (\d+, \d+, \d+) has the following block data: (.*)$')

def stacks(value):
    arr = re.search(r'Items: (\[[^]]*\])', value) if value.startswith('{') else None
    arr = arr[1] if arr else value
    return tuple(sorted((int(re.search(r'Slot: (\d+)b', s)[1]), re.search(r'id: "([^"]+)"', s)[1],
                         int(re.search(r'count: (\d+)', s)[1])) for s in re.findall(r'\{([^{}]*)}', arr)))

def observations(run):
    got = {}; phase = None
    for line in (ROOT / run / 'console.log').read_text().splitlines():
        if m := PHASE.search(line): phase = m.groups()
        if phase and (m := DATA.search(line)):
            coord, value = m.groups()
            if value.lstrip('-').isdigit(): obs = int(value)
            elif value.startswith('{'): obs = (int(re.search(r'TransferCooldown: (-?\d+)', value)[1]), stacks(value))
            else: obs = stacks(value)
            key = (*phase,coord); assert key not in got, key; got[key] = obs
    assert len(got)==2*6*11, (run,len(got))
    return got

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('run'); p.add_argument('reference',nargs='?',default='vanilla-01'); args=p.parse_args()
    expected = observations(args.reference); actual = observations(args.run); assert actual.keys()==expected.keys()
    delta = [k for k in expected if expected[k]!=actual[k]]
    for k in delta: print(*k, 'expected', expected[k], 'got', actual[k], sep='\t')
    print(f'{args.run}: {len(delta)} / {len(expected)} snapshots differ from {args.reference}')
    raise SystemExit(bool(delta))
