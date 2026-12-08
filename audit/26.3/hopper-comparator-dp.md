# Match vanilla comparator rounding on failed hopper pulls

[Review the patch](https://github.com/FurryMileon/lithium/commit/a4aaa911a364188a644482e939bd8589cd8d45d3) · AI-written prototype based on [Lithium `develop` `fa17a1b`](https://github.com/CaffeineMC/lithium/commit/fa17a1b94b112d214c543e95c2e0ca92bd6b5f7e), Minecraft 26.3.

When a hopper fails to pull an item, vanilla can briefly read the reduced inventory. `HopperHelper` predicts that signal by subtracting one item's weight from the rounded total. With `max_stack_size=7`, this can land on the wrong side of a comparator threshold. The hopper can miss an update or queue one that vanilla would not.

## One pass, three sums

```mermaid
flowchart LR
    slot["Next slot's float weight"] --> prefix["P: unchanged prefix"]
    slot --> first["F: first eligible removal"]
    slot --> minimum["M: minimum across removals"]
    prefix -->|"start a new removal from the previous prefix"| minimum
    prefix --> result["Comparator update pattern"]
    first --> result
    minimum --> result
```

Adding the same weight with `float` rounding is monotone. An existing minimum therefore stays a minimum as the remaining slots are added. At each slot the helper compares that minimum with the new removal candidate. The first removal is tracked separately because extraction order can differ from slot order. `F` and `M` are enough to tell whether the first removal changes the signal or only a later one does.

The helper keeps the cast to `float` at each vanilla rounding point. The reciprocal table replaces individual divisions for divisors 1–99 within the positive normal range; larger divisors use direct division. The sums are still accumulated in vanilla slot order. For modded `WorldlyContainer` implementations, the patch does not guarantee the old order or number of eligibility calls after the previous early exit.

## In-game verification

A blocked hopper attempts to pull from a source with `max_stack_size=7` items. Let the circuit tick, then replace the conductive block between the source and the comparator with `air strict`. This does not notify the comparator. A tick that was already queued can see the disconnected input.

| Source | Before disconnect | Vanilla after four ticks | Old Lithium | Patched Lithium |
|---|---:|---:|---:|---:|
| Chest: seven stacks of four | 3 | 0 | 3 | 0 |
| Dropper: two stacks of five | 3 | 3 | 0 | 3 |

<details>
<summary>Dropper reproduction</summary>

Use a new superflat world and run the commands below from the server console. Wait for each tick step to finish before continuing.

```mcfunction
tick freeze
forceload add 0 0
tick step 16
fill 0 79 0 3 79 15 stone
setblock 0 79 2 hopper[facing=down]{Items:[{Slot:0b,id:"minecraft:dirt",count:1},{Slot:1b,id:"minecraft:dirt",count:1},{Slot:2b,id:"minecraft:dirt",count:1},{Slot:3b,id:"minecraft:dirt",count:1},{Slot:4b,id:"minecraft:dirt",count:1}]}
setblock 0 80 2 dropper{Items:[{Slot:0b,id:"minecraft:stone",count:5,components:{"minecraft:max_stack_size":7}},{Slot:1b,id:"minecraft:stone",count:5,components:{"minecraft:max_stack_size":7}}]}
setblock 2 80 2 comparator[facing=west]
setblock 1 80 2 stone
tick step 16
data get block 2 80 2 OutputSignal
setblock 1 80 2 air strict
tick step 4
data get block 2 80 2 OutputSignal
```

</details>

`:fabric:jar` passed. Both circuits and their controls matched stock Minecraft on a dedicated server running Fabric Loader 0.19.5 with only patched Lithium installed. A separate 45,505-case test called the original Minecraft signal method and compared the extracted helper using stack-list and accessor shims; it found no mismatches.

## Cost of rebuilding a cached pattern

Recorded JMH 1.37 means in ns/op on EPYC 7763, Java 25, two forks. These fixtures rebuild the pattern on every invocation; they do not measure cached reads or server tick time.

| Fixture | Old Lithium | Patched Lithium |
|---|---:|---:|
| Chest with partially filled stacks | 605.1 | 250.9 |
| Fully filled chest | 256.5 | 333.0 |
| Dropper max-7 regression | 37.1 | 26.8 |
| Filled brewing-stand fixture | 66.7 | 78.2 |

The old code exits its candidate loop after the first slot in a full chest. This patch still tracks the other removals. The benchmark has no boundary-only resumming variant, so it does not establish which of those approaches is faster.
