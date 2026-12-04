"""Run original 14-lane intersection with optimized pushes or the vanilla insertion fallback."""
import argparse
import json
from pathlib import Path
import re
import sys

here=Path(__file__).resolve().parent
probes=here.parent/'live-hopper'
sys.path.insert(0,str(probes))
import intersection
from probe import Server

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('mode',choices=['vanilla','base','guarded'])
p.add_argument('name')
p.add_argument('--fallback',action='store_true')
a=p.parse_args()
assert Path(a.name).name==a.name and not (a.fallback and a.mode=='vanilla')
s=Server(a.mode,here/a.name,lithium_options={'mixin.block.hopper':'false'} if a.fallback else None)
try:
    r=intersection.run(s,expected_overrides=int(a.fallback))
    (s.run/'intersection.json').write_text(json.dumps(r,indent=2)+'\n')
    # Separate locked identity. With block.hopper disabled the NBT load bypasses setCooldown
    # and does not send an inventory wake: the paused counter proves fallback H actually slept.
    # Default Lithium has stack-list replacement notifications on load, so its counter is active.
    s.send('setblock 15 100 0 redstone_block','setblock 15 101 0 hopper')
    t=s.step(12,s.gametime())
    assert '[Server] LOCKED_WITNESS' in s.send('execute if block 15 101 0 hopper[enabled=false] run say LOCKED_WITNESS')
    s.send('data merge block 15 101 0 {TransferCooldown:4}')
    def counter():
        return int(re.search(r'15, 101, 0 has the following block data: (-?\d+)',s.send('data get block 15 101 0 TransferCooldown'))[1])
    before=counter(); t=s.step(1,t); locked=counter()
    s.send('setblock 15 100 0 air'); t=s.step(1,t); awake=counter()
    witness=[before,locked,awake]
    (s.run/'sleep-witness.json').write_text(json.dumps(witness)+'\n')
    assert witness==([4,4,3] if a.fallback else [4,3,2]),witness
    print(a.mode, 'native push' if a.fallback else 'default',r['lithium_sha256'],r['first_iron_in_barrel'],'sleep witness',witness,flush=True)
    if a.mode=='guarded':
        assert all(r['first_iron_in_barrel'][order+'-control']==7 for order in intersection.ORDERS)
        assert all(r['first_iron_in_barrel'][order+'-contact']==6 for order in ('ADH','DAH','DHA'))
    vanilla=json.loads((probes/'cross-vanilla/intersection.json').read_text())
    base=json.loads((probes/'cross-base/intersection.json').read_text())
    deltas=[]
    for t,lanes in r['samples'].items():
        for lane,row in lanes.items():
            for k,actual in row.items():
                if 'cooldown' in k:continue
                expected=vanilla['samples'][str(t)][lane][k]
                if expected!=actual:deltas.append({'t':t,'lane':lane,'field':k,'vanilla':expected,'base':base['samples'][str(t)][lane][k],'actual':actual})
    (s.run/'intersection-diff.json').write_text(json.dumps(deltas,indent=2)+'\n')
    if a.mode=='guarded':assert not any(d['base']==d['vanilla'] for d in deltas),deltas
finally:
    s.close()
