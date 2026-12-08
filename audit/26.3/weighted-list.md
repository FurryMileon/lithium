# Restore vanilla `WeightedList` semantics

[Review the patch](https://github.com/FurryMileon/lithium/commit/3b3d15c69eb7e85401f62039ed5572bf2cc123a2) · Based on [Lithium `develop` `fa17a1b`](https://github.com/CaffeineMC/lithium/commit/fa17a1b94b112d214c543e95c2e0ca92bd6b5f7e) for Minecraft 26.3. AI-written patch for review.

## What changes

Lithium's backing lists compare entries by identity or do not implement value equality. Vanilla uses `List.copyOf`, so independently built lists of equal weighted entries compare equal. The replacement also lets callers mutate `unwrap()` after the random selector is built. Clearing a one-entry list made `contains` return `false`, but the selector still returned the removed entry.

The patch removes `WeightedListMixin` and its only hash-index implementation. It keeps the independent `EnumMap` optimization in `MobSpawnSettingsMixin`. The game already scans weighted entry values for membership, so removing the index does not change that search. No server-wide speedup was measured.

```mermaid
flowchart LR
    entries["Weighted entries"] --> before["Develop: identity-backed list"]
    entries --> after["Patched: List.copyOf"]
    before -->|"5 or more entries"| index["Build an identity hash index"]
    before --> contains["Membership scans entry values"]
    after --> contains
```

## Reproduce in a world

A trial spawner compares its configured loot tables with the defaults when it writes block-entity NBT. Run these commands in a loaded chunk:

```mcfunction
setblock 2 80 2 minecraft:trial_spawner{normal_config:{loot_tables_to_eject:[{data:"minecraft:spawners/trial_chamber/consumables",weight:1},{data:"minecraft:spawners/trial_chamber/key",weight:1}]}}
execute if data block 2 80 2 normal_config.loot_tables_to_eject run say present
```

| Input | Vanilla | Unpatched Lithium | Patched Lithium |
|---|---|---|---|
| Explicit defaults (`1`, `1`) | No message | `present` | No message |
| Nondefault weights (`2`, `1`) | `present` | `present` | `present` |
| No configuration | No message | No message | No message |

A datapack can observe the extra field. The test did not compare the loot dropped by the spawner.

## Checks

- Fabric and NeoForge JARs built. The trial-spawner comparison ran on Minecraft 26.3 dedicated servers: vanilla, and Fabric Loader 0.19.5 with Lithium as the only installed mod.
- Direct checks on the patched, transformed class found equal lists at sizes 1, 4, 5 and 10. `unwrap().clear()` threw `UnsupportedOperationException`, leaving membership and selection unchanged.
