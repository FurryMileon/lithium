# Lithium 26.3: stalled furnaces, leaf decay, framed maps and biome particles

Tested against vanilla Minecraft Java 26.3, Lithium [develop `d5931b5e`](https://github.com/CaffeineMC/lithium/commit/d5931b5e42d687d3da555a7c6e8e64f1c0ae007e) and `0.26.4+mc26.3`. Lithium was the only mod installed in the modded runs. Each option-off control used the develop jar with just the named option disabled.

## A furnace stops retrying fuel whose burn time can change

If a fuel's burn-time provider returns zero, vanilla leaves the fuel in its slot and tries again next tick. Lithium [puts the unlit furnace to sleep when cooking progress is zero](https://github.com/CaffeineMC/lithium/blob/d5931b5e42d687d3da555a7c6e8e64f1c0ae007e/common/src/main/java/net/caffeinemc/mods/lithium/mixin/world/block_entity_ticking/sleeping/furnace/AbstractFurnaceBlockEntityMixin.java#L48-L63). The input and fuel can sit untouched even after the fuel becomes usable. This affects custom fuel with a varying burn time; ordinary unmodified coal does not need this retry.

**Reproduce without a data pack.** Put one raw iron into each of several ordinary furnaces in a ticking chunk. Give each furnace one coal with this component, replacing the coordinates for each furnace:

```mcfunction
item replace block 4 80 4 container.1 with coal[minecraft:cooking_fuel={burn_time:"minecraft:compostable/low",speed_multiplier:200.0}]
```

In a furnace this built-in provider returns one 30% of the time and zero otherwise. The speed multiplier lets one successful roll produce an ingot. The important measurement is what happens to furnaces that **missed the first roll**.

| Dedicated server, 32 furnaces per run | Ingots after 1 tick | After 40 ticks | After 240 ticks |
|---|---:|---:|---:|
| Vanilla | 10 | 32 | 32 |
| Lithium develop | 9 | 9 | 9 |
| Lithium 0.26.4 | 15 | 15 | 15 |
| Develop, `mixin.world.block_entity_ticking.sleeping.furnace=false` | 7 | 32 | 32 |

**Deterministic reproduction.** In a format-121 data pack, put the following in `data/minecraft/context_int_provider/cooking/time_coal.json` before starting the world:

```json
{"type":"minecraft:conditional","condition":{"type":"minecraft:weather_check","raining":true},"on_true":1600,"on_false":0}
```

Load raw iron and regular coal in clear weather. Wait at least one tick, then run `/weather rain 6000t` without touching the furnace. Vanilla and the option-off control smelted the iron within 300 ticks. Both Lithium builds still held the raw iron and coal after 700 ticks. Removing the coal and putting it back during the same rain made both finish. A second furnace first given coal during rain worked on every build. No recipes changed and no `/reload` was involved.

**Suggested fix:** when a recipe and its output fit, and a nonconstant burn-time provider has just returned zero, keep the furnace ticking so it can reevaluate the provider. Empty furnaces need no change.

## Two leaves can decay in one tick where vanilla allows at most one

Make a 16×16 **vertical sheet** of decaying oak leaves at local **x = 0** in an otherwise empty chunk section. At the default random tick speed of 3, no seed lets vanilla remove two of those leaves in one tick. Both Lithium builds did. This changes which block states can occur, not just which leaf goes first.

| Fresh dedicated server | Ticks with 2+ leaves lost from one sheet, speed 3 (2,160 sheet observations) | Most leaves lost from one sheet in one tick, speed 32 (96 observations) |
|---|---:|---:|
| Vanilla | 0 | 2 |
| Lithium develop | 10 | 6 |
| Lithium 0.26.4 | 16 | 6 |
| Develop, `mixin.world.chunk_ticking.random_block_ticking=false` | 0 | 2 |

**Quick reproduction without a data pack:** In an empty, ticking section with no logs, run the following commands. Wait for each `/tick step` to finish. The last `/fill` both counts the missing leaves and restores the sheet for the next trial.

```mcfunction
tick freeze
gamerule minecraft:random_tick_speed 32
fill 0 80 0 0 95 15 minecraft:oak_leaves[distance=7,persistent=false]
tick step 1
fill 0 80 0 0 95 15 minecraft:oak_leaves[distance=7,persistent=false] replace minecraft:air
```

Repeat the last two commands. **Three or more** replacements in one step rule out vanilla. At speed 3 the threshold is **two**, but takes more trials. Position matters: moving the sheet to local x = 3 gave two losses in vanilla too. At speed 0 no build lost a leaf.

**Why the bound holds:** Vanilla advances `s = 3*s + 1013904223` and takes local x from `(s >> 2) & 15`. Enumerating the 64 possible low-six-bit starting states gives at most one visit to x = 0 in three draws and exactly two in 32. Two visits can address the same leaf, so the number lost can be lower. Lithium’s [sparse-section path](https://github.com/CaffeineMC/lithium/blob/d5931b5e42d687d3da555a7c6e8e64f1c0ae007e/common/src/main/java/net/caffeinemc/mods/lithium/mixin/world/chunk_ticking/random_block_ticking/ServerLevelMixin.java#L65-L94) mixes the bits and selects an index among tickable blocks rather than testing the drawn position. The [earlier change to reduce visible RNG patterns](https://github.com/CaffeineMC/lithium/commit/d17754681f3ca8c8b8841c33c659fef584b1fe98) is relevant: the distinction here is the vanilla spatial bound, not a mismatched seed. If preserving it is desirable, a fast path would need to keep the drawn coordinates, e.g. use an occupancy mask to reject misses.

## Retained: a removed banner stayed on a framed map for 40 extra ticks

A viewer tracked an item frame holding a map but carried no copy. The initial banner arrived on tick 1. After four idle frame polls, the banner was toggled off on tick 41. Both servers removed it immediately; the next map packet actually clearing it on the receiving side arrived on **tick 51 in vanilla** and **tick 91 on both Lithium builds**. Disabling `mixin.entity.framed_maps` restored tick 51. Without the idle polls there was no difference.

The server fixture applied outgoing `ClientboundMapItemDataPacket`s to a receiving map; this measures packet delivery in server ticks, not render latency. Vanilla marks decorations dirty even when removing an absent viewer marker. Lithium [skips that dirty mark](https://github.com/CaffeineMC/lithium/blob/d5931b5e42d687d3da555a7c6e8e64f1c0ae007e/common/src/main/java/net/caffeinemc/mods/lithium/mixin/entity/framed_maps/MapItemSavedDataMixin.java#L48-L55), so idle polls no longer advance the viewer’s modulo-five counter. The next real change can miss its send slot.

## Retained: two data-pack particles never appear separately

Give a biome two `minecraft:visual/ambient_particles` entries, `minecraft:ash` and `minecraft:white_ash`, each with `probability: 0.5`, with no higher registered probability. Vanilla rolls separately. Lithium’s [shared roll](https://github.com/CaffeineMC/lithium/blob/d5931b5e42d687d3da555a7c6e8e64f1c0ae007e/common/src/main/java/net/caffeinemc/mods/lithium/mixin/client_tick/particle/biome_particles/ClientLevelMixin.java#L25-L33) and [per-entry rescaling](https://github.com/CaffeineMC/lithium/blob/d5931b5e42d687d3da555a7c6e8e64f1c0ae007e/common/src/main/java/net/caffeinemc/mods/lithium/mixin/client_tick/particle/biome_particles/AmbientParticleSettingsMixin.java#L15-L31) leave only two possibilities: both particles or neither.

| 8,192 air samples per client run | Neither | Ash only | White ash only | Both |
|---|---:|---:|---:|---:|
| Vanilla | 2,104 | 2,036 | 1,952 | 2,100 |
| Lithium develop and 0.26.4 (each) | 4,082 | 0 | 0 | 4,110 |
| Develop, `mixin.client_tick.particle.biome_particles=false` | 2,104 | 2,036 | 1,952 | 2,100 |

The biome registered in a data pack on both servers. A headless client fixture then counted `addParticle` calls per `ClientLevel.doAnimateTick`, before rendering (level RNG seed 12345). This is a difference in the **joint distribution** for multi-entry biomes, not a claim about stock biomes with one entry.
