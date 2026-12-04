def run(cmd, until, step, out):
    def stack(i, inner, count=1):
        return f'{{Slot:{i}b,id:"minecraft:cobblestone",count:{count},components:{{"minecraft:container":[{{slot:0,item:{{id:"minecraft:{inner}",count:1}}}}]}}}}'
    def count(x,y,z,slot=0):
        cmd(f'data get block {x} {y} {z} Items[{{Slot:{slot}b}}].count')
        return int(until(r'has the following block data: (\d+)').group(1))
    # One compatible-typed slot per dispenser; nested contents initially prevent merging in every lane.
    lanes=[2,6,10,14]
    for z in lanes:
        blocked=','.join(f'{{Slot:{i}b,id:"minecraft:dirt",count:64}}' for i in range(1,9))
        cmd(f'setblock 6 80 {z} dispenser{{Items:[{stack(0,"stone")},{blocked}]}}')
        cmd(f'setblock 5 80 {z} hopper[facing=east]{{Items:[{stack(0,"dirt",2)}]}}')
        cmd(f'setblock 5 81 {z} stone')
    # Previously fixed case: failed extraction must not clamp a source stack loaded above its normal maximum.
    blocked=','.join(f'{{Slot:{i}b,id:"minecraft:dirt",count:1}}' for i in range(5))
    cmd(f'setblock 10 79 5 hopper[facing=down]{{Items:[{blocked}]}}')
    cmd('setblock 10 80 5 chest{Items:[{Slot:0b,id:"minecraft:stone",count:70}]}')
    step(16)
    before=[count(6,80,z) for z in lanes]
    assert before==[1,1,1,1],before
    source='{type:"minecraft:contents",component:"minecraft:container",slot_source:{type:"minecraft:slot_range",slots:"container.0"}}'
    cmd(f'item replace block 5 80 2 {source} with minecraft:stone')
    cmd(f'item replace block 6 80 14 {source} with minecraft:dirt')
    # Ordinary slot replacement, identical final source, should always invalidate the failed transfer.
    cmd('item replace block 5 80 6 container.0 with minecraft:cobblestone[minecraft:container=[{slot:0,item:{id:"minecraft:stone",count:1}}]] 2')
    cmd('data get block 5 80 2 Items'); result=until('has the following block data: (.*)').group(1)
    print('mutated source:',result,flush=True)
    assert 'minecraft:stone' in result and 'minecraft:dirt' not in result, result
    step(1)
    after=[count(6,80,z) for z in lanes]
    cmd('data get block 5 80 2 TransferCooldown'); cooldown=int(until(r'has the following block data: (-?\d+)').group(1))
    step(7)
    before_ready=[count(6,80,z) for z in lanes]
    step(1)
    ready=[count(6,80,z) for z in lanes]
    overstack=count(10,80,5)
    print('destinations before and after 1 gt:', before, after, 'blocked chest count:',overstack,flush=True)
    print('after 8 and 9 gt:', before_ready, ready, 'source cooldown on first transfer:',cooldown,flush=True)
    (out/'observed.txt').write_text(f'before: {before}\nafter 1: {after}\nafter 8: {before_ready}\nafter 9: {ready}\nsource cooldown after 1: {cooldown}\noverstack: {overstack}\n')
    assert after[1:3]==[2,1] and before_ready[1:3]==[2,1] and ready[1:3]==[3,1] and overstack==70
    assert after==[2,2,1,2] and before_ready==after and ready==[3,3,1,3] and cooldown==8, 'in-place edit or subsequent cooldown differs from vanilla'
