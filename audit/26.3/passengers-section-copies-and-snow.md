# Lithium 26.3: passenger advancements, section copies and snowfall

Tested stock Minecraft Java 26.3 against Fabric Loader 0.19.5 with **only Lithium** installed: [develop `bfc6bddc`][revision] and the official **0.26.4** release. Both reproduce the three findings below. Each has a single-option control on develop. No patches were applied. The previously reported villager save loss **no longer reproduces** on this develop revision.

| Where to start | What differs | Scope |
|---|---|---|
| [Riding advancement](#1-a-player-who-already-left-the-boat-can-still-receive-its-riding-advancement) | A second player gets an advancement after the first player's reward detaches their vehicle | Native boat interaction and a vanilla data pack |
| [Chunk section copy](#2-writing-to-a-copied-chunk-section-can-throw-after-changing-the-block) | A block edit throws **after** the new state has been stored | Java method; no save corruption demonstrated |
| [Snow in two dimensions](#3-snow-placement-differs-when-two-dimensions-share-a-biome) | Processing the same coordinates in the other dimension can change where vanilla places snow | Data-pack dimensions; vanilla itself caches the wrong input |

## 1. A player who already left the boat can still receive its riding advancement

[Lithium collects the whole passenger tree before visiting the first passenger][passengers]. Vanilla captures the direct passengers, but traverses each descendant branch as it reaches it. The distinction matters because a `minecraft:started_riding` advancement reward can run a function **during** that traversal. The function can detach a branch before vanilla would visit it.

**Setup:** An outer oak boat has one free seat. Its other passenger is an inner boat carrying a minecart; player B rides the minecart. Give the cart the tag `r4_detach`. Neither player should have the test advancement when player A boards. For a manual setup, assemble the vehicles with `/ride` before enabling the pack. Then have A interact with the **outer** boat normally. Don't replace that final interaction with a command: the timing of nested command functions is part of this case.

In a format-121 data pack, create `data/r4/advancement/mounted.json`:

```json
{"criteria":{"ride":{"trigger":"minecraft:started_riding"}},"rewards":{"function":"r4:detach"}}
```

```mcfunction
# data/r4/function/detach.mcfunction
ride @e[tag=r4_detach,limit=1] dismount
```

| When A boards | A gets advancement | Cart detaches | B stays on cart | B gets advancement |
|---|---|---|---|---|
| Vanilla | Yes | Yes | Yes | **No** |
| Lithium develop or 0.26.4 | Yes | Yes | Yes | **Yes** |
| Develop, `mixin.alloc.deep_passengers=false` | Yes | Yes | Yes | **No** |

**Control:** leave the cart untagged so the reward cannot detach it. Both players then receive the advancement on all builds. Read B's advancement progress, not just the passenger list: the final vehicle arrangement matches even when the awarded progress differs.

The fixture used two server-side `ServerPlayer` instances without connected clients, invoked the boat's native interaction and let the real advancement system run the data-pack function. **Fix to consider:** preserve lazy descendant traversal on the advancement path. An eager list can still be used by callers that actually require a snapshot.

## 2. Writing to a copied chunk section can throw after changing the block

The [random-tick mixin initializes its per-section counters][random] on ordinary construction and during `recalcBlockCounts()`. A `LevelChunkSection.copy()` can lack the backing array. If an edit changes whether the block randomly ticks, the update hook tries to change the missing counters **after** the palette write. The exception does not roll back the edit.

```java
var source = new LevelChunkSection(level.palettedContainerFactory()); // initially air
var copy = source.copy();
copy.setBlockState(0, 0, 0, Blocks.GRASS_BLOCK.defaultBlockState());
```

| Operation on a fresh copy | Vanilla | Lithium develop and 0.26.4 |
|---|---|---|
| Air → grass block | Returns air | `NullPointerException` in `addAt`; copy now contains grass |
| Grass block → stone | Returns grass | `NullPointerException` in `removeAt`; copy now contains stone |
| Air → stone | Returns air | Returns air |

The source retained its original block in every copy test. Editing the original section worked; calling `copy.recalcBlockCounts()` before the edit worked; disabling only `mixin.world.chunk_ticking.random_block_ticking` worked. The ordinary save path examined reads its copy. This is **not evidence of a crashing save or a damaged world**. A fix should give the copy independent random-tick counters; sharing the source's mutable array would introduce a different bug.

## 3. Snow placement differs when two dimensions share a biome

Vanilla's `Biome.getTemperature(pos, seaLevel)` caches by **position only**, although the computation also uses sea level. Two dimensions on the server thread can share the same biome instance and block coordinates. Whichever dimension asks first leaves its temperature in the cache for the other one. [Lithium removes this cache][temperature] and uses the sea level of the dimension being ticked. Its answer makes physical sense, but can differ from vanilla's actual snow placement.

The test used two rainy data-pack dimensions with the same fixed biome (`temperature: 0.30`, `downfall: 0.5`, precipitation enabled). The cold test level had a flat generator with one bedrock layer and sea level −63; the warm one used overworld noise settings and sea level 63. Place stone at Y=174 with air above. Call native `ServerLevel.tickPrecipitation` at the same surface coordinate in the two levels on the same thread. Use a fresh coordinate for each ordering.

| Call order; results in that order | Vanilla | Lithium develop and 0.26.4 | Develop, `mixin.world.temperature_cache=false` |
|---|---|---|---|
| Cold then warm at `(4,175,5)` | Snow, snow | Snow, no snow | Snow, snow |
| Warm then cold at `(8,175,5)` | No snow, no snow | No snow, snow | No snow, no snow |
| Warm only at `(12,175,5)` | No snow | No snow | No snow |

These were actual block placements from deterministic precipitation ticks, not observations from a long weather simulation. No stock-dimension reproduction established. This one is a compatibility decision: matching the result would mean retaining a vanilla cache quirk.

## Smaller Java-level differences

These are independent, reproducible observations, not additional claims of ordinary survival bugs. Each named option, disabled alone on develop, restored the vanilla result for the input shown.

| Method or mechanism | Minimal trigger and observed difference | Lithium option |
|---|---|---|
| [Block-entity world border cache][border] | Warm two smelting furnaces at X=1 and X=8, Z=1, stationary border centered at zero. Directly call `setAbsoluteMaxSize(4)`: the outer furnace is now outside, but advances 3 cooking ticks on Lithium vs 0 on vanilla. An ordinary `setSize(127)` brings both back to 0. Raising the absolute cap to 64 reverses the stale result (0 vs 3); the inner furnace always advances 3. The server normally sets the cap at startup. **Not a `/worldborder set` bug.** | `world.block_entity_ticking.world_border` |
| [Running behavior list][brain] | Start a `DoNothing(100,100)` behavior. Remove it from the list returned by the debug method `getRunningBehaviors()`, then call `stopAll`. Vanilla returned a separate list and stops the behavior. Lithium exposes the cached list; the behavior remains `RUNNING`. Without removal, both stop. | `ai.task.launch` |
| [One behavior at two priorities][brain] | Add the *same instance* of `DoNothing` to `IDLE` at priorities 0 and 1, then tick. Vanilla completes and lists two running entries. **Develop throws `IllegalStateException`** when populating `MaskedList`; release 0.26.4 completes but lists one. Two distinct instances work on both. This is separate from the fixed villager-construction NPE. | `ai.task.launch` |
| [Lazy collision context][context] | A sneaking zombie holds a light block. Create `CollisionContext.of(zombie)`, switch its hand to a stick and clear sneaking, then use the original context for an outline ray at a placed light block. Vanilla hits; Lithium misses. Querying holding/descending before the swap makes both hit. A freshly created context misses on both. | `shapes.lazy_shape_context` |
| [Empty cuboid][cuboid] | `Shapes.box(.5-7.5e-8,0,0,.5+7.5e-8,.5,1)` reports empty on both. `toAabbs()` returns **0 boxes on vanilla, 1 on Lithium**. For `AABB(.25,.75,.25,.75,1.25,.75)`, a Y sweep of `-5e-8` returns the original distance on vanilla and 0 on Lithium. A half slab and a width of `0.25` agreed. | `shapes.specialized_shapes` |
| [Cube coordinates][grid] | In a `5×4×1` cube grid filled up to exclusive bounds `(3,3,1)`, X coordinate 3 and max X are `0.6` on vanilla and `0.6000000000000001` on Lithium. Precomputing a reciprocal and multiplying rounds differently from division. Y coordinate 3 is `0.75` on both. No visible effect shown. | `shapes.precompute_shape_arrays` |
| [Spawn categories][spawn] | Build `new MobSpawnSettings.Builder().noSpawns(MONSTER).build()`. `definedCategories().remove(MONSTER)` throws `UnsupportedOperationException` on vanilla. On Lithium it succeeds and a subsequent `getMobsInCategory(MONSTER)` returns `null`. No normal caller mutating this view was established. | `collections.mob_spawning` |
| [Palette counting and packing][palette] | Set one stone in an air section and change it back to air. Vanilla's count callback omits stone; Lithium also calls it for stone with count **0**. Separately, `pack(strategy).bitsPerEntry()` gives 0 for uniform air and 4 for air plus one stone in vanilla, vs `-1` (unknown) for both on Lithium. Across 16 palette-size cases, reads of 65,536 positions matched through copying, packing/unpacking and packet round trips. **No wrong block read back.** | `chunk.serialization` |

Option names in this table omit the `mixin.` prefix. Except for the shared-behavior exception noted above, the official 0.26.4 release reproduced these develop observations.

## Previous regression: villager survives save and reopen

After [the `onSetActiveActivity` fix][villager], a fresh `/summon villager` succeeded on develop. I also reopened the **same vanilla-created save** used for the earlier failure, containing one tagged villager and one tagged iron golem in the same force-loaded chunk. An untouched vanilla copy, the copy opened on default Lithium, and that Lithium-saved copy reopened on vanilla all contained **one villager and one golem**. No relevant initialization exception appeared. This verifies the fix for that fixture; it does not recover villagers already removed from an older save.

[revision]: https://github.com/CaffeineMC/lithium/commit/bfc6bddc3294675e0bff2f033f1ff569c2c56c22
[passengers]: https://github.com/CaffeineMC/lithium/blob/bfc6bddc3294675e0bff2f033f1ff569c2c56c22/common/src/main/java/net/caffeinemc/mods/lithium/mixin/alloc/deep_passengers/EntityMixin.java#L40-L47
[random]: https://github.com/CaffeineMC/lithium/blob/bfc6bddc3294675e0bff2f033f1ff569c2c56c22/common/src/main/java/net/caffeinemc/mods/lithium/mixin/world/chunk_ticking/random_block_ticking/LevelChunkSectionMixin.java#L32-L95
[temperature]: https://github.com/CaffeineMC/lithium/blob/bfc6bddc3294675e0bff2f033f1ff569c2c56c22/common/src/main/java/net/caffeinemc/mods/lithium/mixin/world/temperature_cache/BiomeMixin.java#L17-L24
[border]: https://github.com/CaffeineMC/lithium/blob/bfc6bddc3294675e0bff2f033f1ff569c2c56c22/common/src/main/java/net/caffeinemc/mods/lithium/mixin/world/block_entity_ticking/world_border/DirectBlockEntityTickInvokerMixin.java#L38-L80
[brain]: https://github.com/CaffeineMC/lithium/blob/bfc6bddc3294675e0bff2f033f1ff569c2c56c22/common/src/main/java/net/caffeinemc/mods/lithium/mixin/ai/task/launch/BrainMixin.java#L67-L104
[context]: https://github.com/CaffeineMC/lithium/blob/bfc6bddc3294675e0bff2f033f1ff569c2c56c22/common/src/main/java/net/caffeinemc/mods/lithium/mixin/shapes/lazy_shape_context/EntityCollisionContextMixin.java#L85-L115
[cuboid]: https://github.com/CaffeineMC/lithium/blob/bfc6bddc3294675e0bff2f033f1ff569c2c56c22/common/src/main/java/net/caffeinemc/mods/lithium/common/shapes/VoxelShapeSimpleCube.java#L116-L123
[grid]: https://github.com/CaffeineMC/lithium/blob/bfc6bddc3294675e0bff2f033f1ff569c2c56c22/common/src/main/java/net/caffeinemc/mods/lithium/mixin/shapes/precompute_shape_arrays/CubePointRangeMixin.java#L20-L32
[spawn]: https://github.com/CaffeineMC/lithium/blob/bfc6bddc3294675e0bff2f033f1ff569c2c56c22/common/src/main/java/net/caffeinemc/mods/lithium/mixin/collections/mob_spawning/MobSpawnSettingsMixin.java#L29-L40
[palette]: https://github.com/CaffeineMC/lithium/blob/bfc6bddc3294675e0bff2f033f1ff569c2c56c22/common/src/main/java/net/caffeinemc/mods/lithium/mixin/chunk/serialization/PalettedContainerMixin.java#L64-L111
[villager]: https://github.com/CaffeineMC/lithium/commit/bcd9f7d5
