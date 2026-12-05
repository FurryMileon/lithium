# Lithium 26.3: mob pushing, framed maps, ambient particles and campfires

Compared vanilla Minecraft Java 26.3 with Lithium [develop `d5931b5e`](https://github.com/CaffeineMC/lithium/commit/d5931b5e42d687d3da555a7c6e8e64f1c0ae007e) and release `0.26.4+mc26.3`. Fabric Loader 0.19.5; Lithium was the only installed mod. Each option-off control used the same develop jar in a fresh JVM.

## 1. A crowded section can miss a push and cramming damage after `/reload`

Removing ladders from `minecraft:climbable` makes zombies standing in them pushable. In a crowded section Lithium can still skip those zombies on the first tick after the reload. The ladder block and the zombies do not need to move.

| First full tick on a dedicated server | Golem X velocity, 25 zombies | Control: 3 zombies |
|---|---:|---:|
| Vanilla | 1.457738 | 0.174929 |
| Lithium develop | 0.758024 | 0.174929 |
| Lithium 0.26.4 | 0.758024 | 0.174929 |
| Develop, `mixin.entity.collisions.unpushable_cramming=false` | 1.457738 | 0.174929 |

<details>
<summary>Reproduction with console commands and a data pack</summary>

1. In a fresh flat world, force-load chunk `(0,0)`, wait for it to tick, freeze time with `/tick freeze`, and set the time to midnight. Place stone at `(3,80,4)` and `ladder[facing=east]` at `(4,80,4)`.
2. Summon the golem **first**, then run the zombie command 25 times. The offsets keep both kinds on the ladder with intersecting hitboxes. For the sparse control use Y=112 and three zombies in another section.

   ```mcfunction
   summon iron_golem 4.82 80 4.5 {Tags:["crowd"],NoAI:1b,NoGravity:1b,PersistenceRequired:1b,Silent:1b}
   summon zombie 4.48 80 4.5 {NoAI:1b,NoGravity:1b,PersistenceRequired:1b,Silent:1b}
   ```

3. `/tick step 4` and wait for completion. The golem's motion should be zero. Add a format-121 data pack with `data/minecraft/tags/block/climbable.json` containing `{"replace":true,"values":[]}`. Run `/reload` while still frozen. Wait until `/execute if block 4 80 4 #minecraft:climbable` no longer succeeds.
4. `/tick step 1`, wait for completion, then `/data get entity @e[tag=crowd,limit=1] Motion`. Motion is the better readout: cramming damage also depends on a random roll.

</details>

**Cause and duration.** Lithium [filters sections with many non-pushable candidates](https://github.com/CaffeineMC/lithium/blob/d5931b5e42d687d3da555a7c6e8e64f1c0ae007e/common/src/main/java/net/caffeinemc/mods/lithium/mixin/entity/collisions/unpushable_cramming/EntitySectionMixin.java#L46-L78). A tag reload changes which blocks are climbable without invalidating the populated mask. In a separate server fixture, `onClimbable()` was already false on both builds. With the cramming roll held fixed, vanilla's first golem query returned 25 zombies and the golem took 6 damage; Lithium returned none and it took 0. A section not queried before the reload returned all 25 on both. After the zombies' next `baseTick`, the warmed Lithium query also returned 25. This case does not involve elytra.

**Fix to consider:** invalidate the populated pushability masks when block tags are rebound. There is no need to disable filtering on ordinary ticks.

## 2. A removed banner stays on a framed map for 40 extra ticks

With a map in a frame and no copy in the viewer's inventory, let the viewer receive the banner, wait four idle frame polls, then toggle the banner off. The server removes the decoration immediately on both builds. The difference is **when the viewer gets the removal**.

| Server build | Removal on server | First tick without the banner in the receiving map |
|---|---:|---:|
| Vanilla | 41 | 51 |
| Lithium develop | 41 | 91 |
| Lithium 0.26.4 | 41 | 91 |
| Develop, `mixin.entity.framed_maps=false` | 41 | 51 |

**Reproduction:** place a tracked item frame with a filled map and a white banner in its mapped area. Register the banner with `MapItemSavedData.toggleBanner`; the initial packet arrived on tick 1. Leave the map unchanged through tick 41, then call `toggleBanner` again at the same position. Advance normal server ticks with the same frame and viewer. The fixture applied the real outgoing `ClientboundMapItemDataPacket`s to a second map via `applyToMap`; it did not count rendered frames. Without the four idle polls, both builds cleared the banner on the fifth post-removal poll. Without removing it, both kept it.

**Why:** vanilla marks decorations dirty even when removing an absent viewer marker. While dirty, polling advances a per-viewer modulo-five counter. Lithium [skips that dirty mark when nothing was removed](https://github.com/CaffeineMC/lithium/blob/d5931b5e42d687d3da555a7c6e8e64f1c0ae007e/common/src/main/java/net/caffeinemc/mods/lithium/mixin/entity/framed_maps/MapItemSavedDataMixin.java#L48-L55), so idle polls leave the counter in a different phase. The next *real* change can miss its vanilla send slot. **Fix to consider:** track when a decoration update is due separately from whether there is a changed payload. Test the next real update after 0–4 idle polls, not just the total number of packets saved.

## 3. Two ambient particle types spawn together instead of independently

A biome can specify two ambient particles, each with its own spawn chance. Vanilla can emit ash alone, white ash alone, both or neither at a sampled position. With both chances set to 0.5 and no higher registered chance, Lithium emitted **both or neither, never just one**. Counting either particle by itself hides the difference.

| Client, 8,192 samples each | Neither | Ash only | White ash only | Both |
|---|---:|---:|---:|---:|
| Vanilla | 2,104 | 2,036 | 1,952 | 2,100 |
| Lithium develop | 4,082 | 0 | 0 | 4,110 |
| Lithium 0.26.4 | 4,082 | 0 | 0 | 4,110 |
| Develop, `mixin.client_tick.particle.biome_particles=false` | 2,104 | 2,036 | 1,952 | 2,100 |

**Why:** Lithium [rolls once for the whole position](https://github.com/CaffeineMC/lithium/blob/d5931b5e42d687d3da555a7c6e8e64f1c0ae007e/common/src/main/java/net/caffeinemc/mods/lithium/mixin/client_tick/particle/biome_particles/ClientLevelMixin.java#L25-L33), then [divides each entry’s chance by the highest chance seen](https://github.com/CaffeineMC/lithium/blob/d5931b5e42d687d3da555a7c6e8e64f1c0ae007e/common/src/main/java/net/caffeinemc/mods/lithium/mixin/client_tick/particle/biome_particles/AmbientParticleSettingsMixin.java#L15-L31). When both entries equal that maximum, passing the first roll guarantees both particles. Vanilla rolls for each entry separately.

<details>
<summary>Reproduction: data pack and client measurement</summary>

Use data pack format 121. The following `data/audit/worldgen/biome/ash_test.json` registered successfully in both vanilla and Lithium:

```json
{
  "has_precipitation": false, "temperature": 2, "downfall": 0,
  "effects": {"water_color": "#3f76e4"}, "carvers": [], "features": [],
  "attributes": {"minecraft:visual/ambient_particles": [
    {"particle": {"type": "minecraft:ash"}, "probability": 0.5},
    {"particle": {"type": "minecraft:white_ash"}, "probability": 0.5}
  ]}
}
```

The client measurement called the real `ClientLevel.doAnimateTick` 8,192 times at air, with radius 1, a null marker block and level RNG seed 12345. A headless fixture supplied the two decoded entries through a native `EnvironmentAttributeSystem` and recorded `addParticle` calls per invocation, before rendering. This was not a visual count and does not establish a difference for stock biomes with a single entry. A full stone block produced no particles on any lane. Creating an unrelated entry with probability 1 restored single-particle events on develop without changing the tested pair.

</details>

**Fix to consider:** retain vanilla’s per-entry rolls. A fast path for a provably empty particle list need not consume any RNG. A regression test should count *joint* outcomes, not just the two totals.

## 4. Applying container contents to an idle lit campfire does not wake it

`CampfireBlockEntity` accepts item contents through `applyComponentsFromItemStack`, but Lithium’s [wake-up hooks](https://github.com/CaffeineMC/lithium/blob/d5931b5e42d687d3da555a7c6e8e64f1c0ae007e/common/src/main/java/net/caffeinemc/mods/lithium/mixin/world/block_entity_ticking/sleeping/campfire/CampfireBlockEntityMixin.java#L40-L57) cover `placeFood` and NBT loading, not this path. Once the lit campfire has [gone to sleep](https://github.com/CaffeineMC/lithium/blob/d5931b5e42d687d3da555a7c6e8e64f1c0ae007e/common/src/main/java/net/caffeinemc/mods/lithium/mixin/world/block_entity_ticking/sleeping/campfire/lit/CampfireBlockEntityMixin.java#L22-L31), even a subsequent `setChanged()` leaves the new food uncooked.

**Reproduction (server-side Java):** Place a fresh lit campfire in an entity-ticking chunk and let the normal block-entity phase run once while it is empty. Then run:

```java
var carrier = new ItemStack(Items.CAMPFIRE);
carrier.set(DataComponents.CONTAINER,
    ItemContainerContents.fromItems(List.of(new ItemStack(Items.POTATO))));
fire.applyComponentsFromItemStack(carrier);
fire.setChanged();
```

- **Vanilla:** slot empty, one baked potato dropped on the next block-entity phase. Applying the component to a fresh campfire does not initialize the normal 600-tick cooking timer.
- **Lithium develop and 0.26.4:** the raw potato was still in the slot after 20 phases; no baked potato dropped. Disabling only `mixin.world.block_entity_ticking.sleeping.campfire.lit` restored the vanilla result on develop.
- **Controls:** applying the component *before* the first empty phase cooked it next phase on all builds. Inserting food through `placeFood` *after* that empty phase cooked it in 600 phases on all builds. Editing `fire.getItems().set(0, potato)` and calling `setChanged()` reproduced the component result.

This is a **Java caller** difference on a live Minecraft GameTest server, not a claim that right-clicking a campfire is broken. It does not depend on a second mod or a custom burn timer. **Fix to consider:** wake an idle campfire when its contents are applied; also honor `setChanged()` after live slot edits. Keep the empty, untouched case asleep.
