# Lithium 26.3: recipe reloads, projectile tags and rider navigation

Three differences from vanilla, reproduced on both **Lithium 0.26.4** and [**develop `c9190955`**](https://github.com/CaffeineMC/lithium/commit/c91909556734401c1ab82c66043fa6bfc85b9228). The baseline was stock Minecraft Java 26.3; the comparison used Fabric with Lithium as the only mod and default settings. Each finding has a single-option control. **No fixes were applied or benchmarked.**

| Finding | Trigger | Observable difference |
|---|---|---|
| [Sleeping machines](#1-sleeping-machines-miss-a-recipe-reload) | A data pack makes an existing input valid | A furnace and a brewing stand stay idle until an inventory change |
| [Projectile targets](#2-a-reloaded-projectile-tag-leaves-an-old-exclusion-in-place) | A data pack adds a previously queried type to `redirectable_projectile` | A fireball passes through a newly spawned, tagged ender pearl |
| [Rider navigation](#3-a-mounted-rider-can-register-the-wrong-navigation) | The mount's AI is disabled while the rider stays mounted | The rider keeps a path through a newly placed obstacle |

## 1. Sleeping machines miss a recipe reload

The [furnace](https://github.com/CaffeineMC/lithium/blob/c91909556734401c1ab82c66043fa6bfc85b9228/common/src/main/java/net/caffeinemc/mods/lithium/mixin/world/block_entity_ticking/sleeping/furnace/AbstractFurnaceBlockEntityMixin.java#L60-L97) and [brewing stand](https://github.com/CaffeineMC/lithium/blob/c91909556734401c1ab82c66043fa6bfc85b9228/common/src/main/java/net/caffeinemc/mods/lithium/mixin/world/block_entity_ticking/sleeping/brewing_stand/BrewingStandBlockEntityMixin.java#L59-L82) can go to sleep when no recipe matches. Reloading the recipes can make the same inventory usable without changing a single slot. Vanilla checks the new recipe on its next tick; the sleeping machine misses it.

**Reproduction.** In a ticking, force-loaded chunk, place a normal furnace with flint and coal, and a brewing stand with a water bottle, nether wart and blaze powder. Start with the brewing recipe filtered out and no smelting recipe for flint. Let ten ticks pass. Restore the brewing recipe and add a flint → glass recipe with one `/reload`. Wait for the reload to finish; do not touch either inventory. The two cases can also be run separately.

<details>
<summary>Exact data pack changes (Minecraft 26.3)</summary>

Start with this `pack.mcmeta`. Run `/reload` and wait for it to complete **before** filling the machines:

```json
{"pack":{"description":"Recipe reload check","min_format":121,"max_format":121},"filter":{"block":[{"namespace":"minecraft","path":"recipe/brewing/potion_water_nether_wart\\.json"}]}}
```

For the second reload, remove the `filter` field and create `data/check/recipe/flint_glass.json`:

```json
{"type":"minecraft:smelting","category":"blocks","ingredient":"minecraft:flint","result":{"id":"minecraft:glass"},"cookingtime":200,"experience":0}
```

For exact tick counts, use `/tick freeze`, step the requested number of ticks, and read `cooking_time_spent` or `BrewTime` with `/data get block`. The table reports ticks **after the second reload finished**.

</details>

| Server | Furnace progress at tick 8 | Brewing time remaining at tick 8 | Products at tick 410 |
|---|---:|---:|---|
| Vanilla | 8 | 393 | Glass and awkward potion |
| Lithium 0.26.4 | 0 | 0 | Neither |
| Lithium develop | 0 | 0 | Neither |
| Develop, only brewing-stand sleep disabled | 0 | 393 | Awkward potion only |
| Develop, only furnace sleep disabled | 8 | 0 | Glass only |

The controls used `mixin.world.block_entity_ticking.sleeping.brewing_stand=false` and `mixin.world.block_entity_ticking.sleeping.furnace=false`, respectively. Removing and reinserting the same ingredient made each stalled machine finish. No items were lost. Unlike [#765](https://github.com/CaffeineMC/lithium/issues/765), the missed event here is a **recipe change**, not fuel insertion. Smokers and blast furnaces were not tested.

**Fix to consider:** wake loaded sleeping machines for one recipe check after a successful server-data reload. A machine that is already working should keep its progress; one whose input is still invalid can go back to sleep.

## 2. A reloaded projectile tag leaves an old exclusion in place

Lithium [classifies projectile targets](https://github.com/CaffeineMC/lithium/blob/c91909556734401c1ab82c66043fa6bfc85b9228/common/src/main/java/net/caffeinemc/mods/lithium/common/entity/projectile/ProjectileEntityClassGroups.java#L53-L78) partly by the current `minecraft:redirectable_projectile` tag. If it has already excluded a type, the [collision query](https://github.com/CaffeineMC/lithium/blob/c91909556734401c1ab82c66043fa6bfc85b9228/common/src/main/java/net/caffeinemc/mods/lithium/mixin/entity/projectile_projectile_collisions/ProjectileUtilMixin.java#L23-L35) can keep skipping that type after a reload. This applies even to a **new entity in a new section**, not just the original pearl.

**Reproduction.** In a fresh flat world, `/forceload add 4 4`, wait for the chunk to tick, then `/tick freeze`. Leave the flight path at Y=80 clear. Before changing the tag, fire the first shot:

```mcfunction
summon ender_pearl 6.5 80.5 4.5 {Tags:["r3_pearl"],NoGravity:1b}
summon fireball 4.5 80.5 4.5 {Tags:["r3_ball"],Motion:[2.8d,0d,0d],ExplosionPower:0b}
tick step 1
```

1. After that step, `execute if entity @e[tag=r3_ball]` succeeds on both servers. This first shot matters: it exercises the filter while pearls are still untagged.
2. In a format-121 data pack, add `data/minecraft/tags/entity_type/redirectable_projectile.json` containing `{"replace":false,"values":["minecraft:ender_pearl"]}`. Run `/reload`. Wait until `execute if entity @e[tag=r3_pearl,type=#minecraft:redirectable_projectile]` succeeds.
3. Run `kill @e[tag=r3_ball]` and `kill @e[tag=r3_pearl]`, then repeat the two summons and the single tick. Check whether the new fireball still exists.

| After adding pearls to the tag | Result of the second shot |
|---|---|
| Vanilla | Fireball hits the pearl and is consumed |
| Lithium 0.26.4 and develop | Fireball survives; the pearl is missed |
| Develop with `mixin.entity.projectile_projectile_collisions=false` | Fireball is consumed |

A stone block in the same flight path stopped the fireball on every build. In a fresh develop process where the tag was loaded **before the first query**, the pearl was hit. An independent probe also checked the pearl's redirection directly and found that a previously unqueried snowball type worked after the same reload.

**Fix to consider:** keep projectile types with tag-dependent pickability in the candidate set and let the live predicate decide. If tag-based pruning stays, both the type classification and the populated section lists need to reflect reloads.

## 3. A mounted rider can register the wrong navigation

A rider's effective navigation can switch from the mount's to its own **without a dismount**. Lithium's [navigation registration](https://github.com/CaffeineMC/lithium/blob/c91909556734401c1ab82c66043fa6bfc85b9228/common/src/main/java/net/caffeinemc/mods/lithium/mixin/entity/inactive_navigations/MobMixin.java#L46-L85) can still point to the mount's old navigation. When a solid block is placed, vanilla recomputes the rider's path; Lithium can leave it crossing that block.

**Reproduction sequence.** The deterministic server-level fixture used a bow-equipped skeleton riding a spider on a flat stone floor. With the skeleton still mounted, it applied `NoAI:1b` to the spider via the `/data merge` backend. The skeleton then used its own navigation. Its native bow goal planned a route to an iron golem across `(8, 80, 8)`. The fixture placed stone at that position, dismounted the skeleton and ran 80 native skeleton ticks. It did not advance the entire server for those 80 ticks.

| Server | Path after stone placement | Skeleton after 80 ticks |
|---|---|---|
| Vanilla | Replaced; avoids the stone | Detoured, X = 11.11 |
| Lithium 0.26.4 and develop | Unchanged; crosses the stone | Stopped at X = 7.70 |
| Develop with `mixin.entity.inactive_navigations=false` | Replaced; avoids the stone | Detoured, X = 11.11 |

The unmounted skeleton detoured on both builds. A separate baby-zombie-on-chicken test reproduced the stale path with an oak fence; it checked the path, not the zombie's subsequent movement. The mount's AI was changed deliberately in both tests. **A naturally occurring survival trigger has not been established.**

**Fix to consider:** refresh dependent riders' registration when control of their navigation changes, including while they remain mounted. A regression test should check that a block update replaces the path and that the rider can actually get past the block.

## Two observations not counted above

- **Elytra in vines — known limitation.** In a crowded section, a gliding zombie in vines received no horizontal push on Lithium, versus `0.031622777` on vanilla. The sparse-section and optimization-off controls matched vanilla. The [mixin already documents this case](https://github.com/CaffeineMC/lithium/blob/c91909556734401c1ab82c66043fa6bfc85b9228/common/src/main/java/net/caffeinemc/mods/lithium/mixin/entity/collisions/unpushable_cramming/package-info.java); the test set the zombie's gliding state explicitly.
- **Water spread — method difference only.** Above an open drain, `getSpread` returned north on Lithium and no sideways direction on vanilla. The actual fluid tick sent water down on **both** and left the north cell dry. Closing the drain, or supplying three adjacent sources, also produced matching block placements. No in-game water-flow bug demonstrated by this layout.
