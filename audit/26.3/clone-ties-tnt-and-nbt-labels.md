# Lithium 26.3: copied block ticks, TNT fuses and NBT labels

Compared Minecraft Java 26.3 without mods, Fabric with Lithium **0.26.4**, and Fabric with Lithium [**develop `d5931b5e`**](https://github.com/CaffeineMC/lithium/commit/d5931b5e42d687d3da555a7c6e8e64f1c0ae007e). No other mods were installed. Each finding below has an option-off control on develop. The first three change an observable result; the last two concern Java callers only.

## 1. `/clone` can change which command block writes last after a world is reopened

On reload, vanilla assigns sub-tick order **per chunk**, starting at minus the number of saved ticks in that chunk. If four chunks each have one pending tick, all four get `−1`. Cloning those blocks into one chunk preserves the tie: the four new ticks have the same due time, priority and sub-tick order (`0`). Vanilla's priority queue and [Lithium's tick queue][queue] drain that tie differently. **There is no disagreement about which ticks were saved or when they are due.**

Each of four impulse command blocks at Y=151 sets `(8,151,8)` to a different wool color. In `(X,Z)` order: `(15,15)` red, `(15,16)` blue, `(16,15)` green, `(16,16)` yellow. Power them with one `fill 15 150 15 16 150 16 redstone_block`. Save *before* the next block tick, reopen, then run `clone 15 151 15 16 151 16 56 151 56`. Observe the four **destination** ticks in isolation so the original command blocks cannot overwrite the result.

| Destination writes, in order | Vanilla 26.3 | Lithium 0.26.4 and develop | Develop, `mixin.world.tick_scheduler=false` |
|---|---|---|---|
| Without reopening; four distinct sub-tick orders | red → green → blue → **yellow** | same | same |
| After reopening; four equal sub-tick orders | red → yellow → green → **blue** | red → blue → green → **yellow** | same as vanilla |

The order trace used a real saved region and the native block tick for each dequeued entry. **A second test using only console commands and normal dedicated-server ticking reproduced the final colors** on four copies of one vanilla flat-world save. A normal-terrain control gave yellow on *all* builds; those four source chunks already had 160, 184, 154 and 143 pending block ticks respectively, not one apiece. The blue result is a tie-break observed on this version, not a guarantee about all priority queues.

<details>
<summary>Repeat on a fresh flat dedicated server (no data pack)</summary>

Use a one-layer bedrock superflat world without features, away from other players. On vanilla, freeze ticking and force-load the test area. Wait for the chunks to load before entering the `setblock` commands.

```mcfunction
tick freeze
gamerule minecraft:command_blocks_work true
forceload add 16384 16384 16447 16447
setblock 16399 151 16399 command_block[facing=up]{Command:"setblock 16392 151 16392 red_wool"}
setblock 16399 151 16400 command_block[facing=up]{Command:"setblock 16392 151 16392 blue_wool"}
setblock 16400 151 16399 command_block[facing=up]{Command:"setblock 16392 151 16392 green_wool"}
setblock 16400 151 16400 command_block[facing=up]{Command:"setblock 16392 151 16392 yellow_wool"}
fill 16399 150 16399 16400 150 16400 redstone_block
forceload remove 16384 16384 16447 16447
save-all flush
stop
```

Reopen a **copy** of the world for each lane. Freeze before loading the distant source; wait for the chunks to load again. After cloning, clear the original command blocks so only the copies can write. Read the output after both stepped ticks have run.

```mcfunction
tick freeze
forceload add 16384 16384 16447 16447
clone 16399 151 16399 16400 151 16400 16440 151 16440
fill 16399 151 16399 16400 151 16400 air
tick step 2
execute if block 16392 151 16392 blue_wool run say BLUE
execute if block 16392 151 16392 yellow_wool run say YELLOW
```

</details>

## 2. With the same random state, a different TNT block detonates first

Vanilla collects affected positions into a `HashSet<BlockPos>`, shuffles the resulting list, then visits blocks. A TNT block draws its fuse when visited. Lithium [collects packed positions in a `LongOpenHashSet`][blast] and, by default, [can omit air from that list][air]. Changing the list order changes **which block gets which draw**. Changing its length can change the draws themselves.

At `(8.5,180,8.5)` in open air, detonate one stationary primed TNT with fuse 1. Place a TNT block two blocks away in each cardinal direction. Immediately before the priming blast, set the **level RNG** to the listed seed. Tick the actual primed entities until the first secondary blast. These are RNG seeds, not world seeds.

| Level RNG seed | First secondary blast: vanilla | First secondary blast: Lithium 0.26.4 and develop |
|---:|---|---|
| 0 | north, tick 11 | east, tick 13 |
| 1 | south, tick 12 | south, tick 13 |
| 2 | south, tick 13 | east, tick 10 |
| 3 | west, tick 11 | east, tick 16 |

Disabling `mixin.world.explosions.block_raycast` matched vanilla in **12/12** cases (four seeds × zero, one or four surrounding TNT blocks). Disabling only `mixin.world.explosions.block_raycast.skip_air` recovered the four fuse **values** at seed 0, but the 11-tick fuse went east rather than north. This is a seeded replay difference, not evidence of a directional bias or of an average change in fuse length. Entity ticks were stepped directly, not timed with a wall clock.

## 3. An unchanged command reports success after switching a vanilla save to Lithium

[Lithium changes the backing map of `CompoundTag`][nbt]. At normal logging settings the NBT text component renders compound entries in iteration order. Although compound keys have no defined semantic order, a bossbar name retains the **rendered text**. That makes the difference observable via `execute store success`, not just in console formatting.

Run these commands on vanilla 26.3, then save and stop:

```mcfunction
scoreboard objectives add nbt_result dummy
data modify storage r5:labels v set value {a:1,b:2,c:3}
bossbar add r5:label {nbt:"v",storage:"r5:labels",plain:true}
save-all flush
```

Reopen separate copies of that save and run the following pair **twice**, without editing storage:

```mcfunction
execute store success score Changed nbt_result run bossbar set r5:label name {nbt:"v",storage:"r5:labels",plain:true}
scoreboard players get Changed nbt_result
```

| Reopened with | First / second success score | Name after first command |
|---|---|---|
| Vanilla | `0 / 0` | `{a: 1, b: 2, c: 3}` |
| Lithium 0.26.4 or develop | `1 / 0` | `{c: 3, b: 2, a: 1}` |
| Develop, `mixin.alloc.nbt=false` | `0 / 0` | `{a: 1, b: 2, c: 3}` |

Fresh dedicated servers also agreed on a one-key label. The data values did not change. A map author who needs a stable label can render named fields explicitly rather than render an entire compound.

## Two smaller Java-level differences

| Method | Reproduction and limits |
|---|---|
| [Composter sided slots][composter] | Save the array returned by an **empty** composter's `getSlotsForFace(UP)`. Change its element from `0` to `1`, then call native `HopperBlockEntity.suckInItems` below a **different, full** composter. Vanilla gives the hopper one bone meal and empties the composter. Lithium returns the same array for `DOWN` on the second composter: no meal transfers and its level stays at 8. Resetting the element to `0` restores extraction, as does `mixin.alloc.composter=false`. **No vanilla caller mutating this returned array was established**; this is not a report that ordinary composters stop working. |
| [Portal candidate distance][distance] | A portal POI at `(4,80,4)` is found by `PortalForcer.findClosestPortalPosition` with a 16-block horizontal radius and query Y=46,420 on all builds. At Y=46,421 vanilla still finds it; Lithium's checked `int` square of the vertical difference overflows. `mixin.ai.poi.fast_portals=false` matches vanilla. Direct Java call outside normal build heights; no player portal failure demonstrated. |

[queue]: https://github.com/CaffeineMC/lithium/blob/d5931b5e42d687d3da555a7c6e8e64f1c0ae007e/common/src/main/java/net/caffeinemc/mods/lithium/common/world/scheduler/OrderedTickQueue.java#L96-L119
[blast]: https://github.com/CaffeineMC/lithium/blob/d5931b5e42d687d3da555a7c6e8e64f1c0ae007e/common/src/main/java/net/caffeinemc/mods/lithium/mixin/world/explosions/block_raycast/ServerExplosionMixin.java#L229-L266
[air]: https://github.com/CaffeineMC/lithium/blob/d5931b5e42d687d3da555a7c6e8e64f1c0ae007e/common/src/main/java/net/caffeinemc/mods/lithium/mixin/world/explosions/block_raycast/ServerExplosionMixin.java#L415-L431
[nbt]: https://github.com/CaffeineMC/lithium/blob/d5931b5e42d687d3da555a7c6e8e64f1c0ae007e/common/src/main/java/net/caffeinemc/mods/lithium/mixin/alloc/nbt/CompoundTagMixin.java#L30-L60
[composter]: https://github.com/CaffeineMC/lithium/blob/d5931b5e42d687d3da555a7c6e8e64f1c0ae007e/common/src/main/java/net/caffeinemc/mods/lithium/mixin/alloc/composter/ComposterMixin.java#L15-L44
[distance]: https://github.com/CaffeineMC/lithium/blob/d5931b5e42d687d3da555a7c6e8e64f1c0ae007e/common/src/main/java/net/caffeinemc/mods/lithium/common/util/Distances.java#L53-L66
