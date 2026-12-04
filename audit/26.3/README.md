# Lithium 26.3 vanilla parity findings

[Read the illustrated report on GitHub Pages](https://furrymileon.github.io/lithium/).

AI-written patches for review, based on [CaffeineMC/lithium `c9190955`](https://github.com/CaffeineMC/lithium/commit/c91909556734401c1ab82c66043fa6bfc85b9228). Each in-game comparison used fresh dedicated servers: stock Minecraft 26.3, or Fabric Loader 0.19.5 with Lithium as the only installed mod. The two easiest failures to reproduce are a stuck hopper and a missed comparator update.

## A hopper can stay stuck after its input becomes insertable

`LithiumStackList` ignores changes to item components when the outer stack keeps the same identity and count. A cached failed insertion can therefore survive a change that makes two stacks mergeable.

A hopper faces a dispenser. Both hold cobblestone with nested `minecraft:container` contents, initially different; the other dispenser slots are full. Use `/item replace block` with the `contents` slot selector to make the nested items match. Vanilla inserts one cobblestone on the next tick. On Lithium the destination count stays at one. Editing the destination's nested item also reproduces this. Replacing the whole source stack works on both servers.

[Fix: notify inventory listeners after the component write](https://github.com/FurryMileon/lithium/commit/e38ddbf80822730e554a390a4ae2d24019b2f30f). This commit is on a **separate branch** based directly on upstream. Four native lanes matched vanilla at ticks 1, 8 and 9; the source cooldown after the first transfer was 8. The [method probe](aliases/ComponentProbe.java) also matched 12/12 occupancy, fullness and signal observations, including changes to `MAX_STACK_SIZE`. No shared `ItemStack` is needed for the game case. [Fixture](aliases/contents.py) · [vanilla](aliases/contents-matrix-vanilla/observed.txt) · [upstream](aliases/contents-matrix-base/observed.txt) · [fix](aliases/contents-matrix-fix/observed.txt).

## A failed extraction can miss a comparator update

Subtracting one item's weight from the rounded total need not give the same `float` as summing the reduced inventory in slot order. Put 64 stone in each of a furnace's input and fuel slots, and two stone with `minecraft:max_stack_size=7` in the output. A hopper below tries and fails to extract. The brief reduction should take the signal from 11 to 10; Lithium predicts 11. Silently disconnect the comparator with `setblock … air strict`: vanilla's scheduled update drops it to 0; upstream Lithium leaves it at 11.

[Fix: replay in slot order when exact subtraction is not guaranteed](https://github.com/FurryMileon/lithium/commit/76f8e6f15884abef984af65c55d43a6a5631f958). Ordinary exactly representable sums keep the fast path. For other sums the fix can scan the inventory per eligible slot. The four-lane [native fixture](aliases/comparator.py) and five [method cases](aliases/Probe.java), including second-half double-chest slots, matched vanilla. [Vanilla](aliases/vanilla-c/observed.txt) · [upstream](aliases/lithium-c/observed.txt) · [fix](final-verify/comparator/observed.txt).

## Hopper cooldown: same-owner rebind, pre-phase transfers and skipped ticks

A same-owner block-state rebind can discard a sleeping receiver's one-tick delay. With block-entity order **source hopper A, daylight detector D, receiver H**, A transfers to H, D unlocks H, then H runs. Upstream delivers iron to the barrel at **T+6**; vanilla delivers at **T+7**. The order alone does not determine the answer: if a falling item triggers A *before* the block-entity pass, vanilla delivers at T+6 instead.

[Guarded rebind fix](https://github.com/FurryMileon/lithium/commit/a6adce5b2ebbfbf93d3f87f13dda40b04a511592). Preserve the temporary delay across a rebind only when the sending hopper has the current tick's stamp. The unqualified version regressed three contact cases and is not included. With the guard, **9/12** first-delivery results match vanilla, up from **8/12** on upstream. That includes all six no-contact orders. Both the optimized and native insertion paths passed the targeted case; the replacement/removal and cooldown controls also passed. [Crossover fixture](live-hopper/intersection.py) · [vanilla](live-hopper/cross-vanilla/intersection.json) · [upstream](live-hopper/cross-base/intersection.json) · [guarded](hopper-prephase/guarded-optimized-x02/intersection.json) · [native insertion fallback](hopper-prephase/guarded-fallback-x01/intersection.json).

Two problems remain:

* A transfer initiated by item contact compares the **last actual tick** of both hoppers. A sleeping sender or receiver can make it one tick late. The guard does not change the three remaining contact-order failures.
* A loaded receiver beyond the stationary world border, or in a loaded but non-block-ticking chunk, can receive an item without ticking. Vanilla sets cooldown 8 and delivers on the eighth eligible tick. Lithium sets 7 and delivers on the seventh. The guarded branch still differs on the same 20/132 observations as upstream. [Fixture](border/run.py) · [differences](border/base-01.gate-diff.tsv).

A separate [clock reference patch](patches/alternative-hopper-clock.patch), applied **alone to upstream**, leaves the bound ticker installed, records its eligible visits and skips only the idle transfer search. It matched all 132 border observations, [398 additional observations](border/reference-replays.tsv) and the crossover fixture. It costs more: with 4,096 powered idle hoppers, two fresh JVMs measured whole-tick medians of **61 and 72 µs** for the reference, **15 and 10 µs** upstream, **136 and 131 µs** vanilla. This is a correctness reference, not a recommendation to ship it as the new sleeper.

### Can a block entity create another during the block-entity pass?

Yes. A sculk catalyst can grow a sensor or shrieker inside its own tick. A deterministic vanilla test also shows why creation order cannot replace actual dispatch order: a moving piston finishes placing a redstone block, which powers a LOAD structure block and places hopper A during BE iteration. A scheduled command places B directly in the active list before A's pending ticker is appended. Under one double chest **B gets the only diamond**. Directly powering LOAD instead lets **A get it**. Both outcomes were observed without a debugger. [Setup commands](be-creation/piston-setup.commands) · [fresh-world runner](be-creation/race.py) · [native caller frames](be-creation/caller-frames.txt). This example describes vanilla, not a Lithium bug by itself.

## Other independent findings

| Defect | Evidence and scope | Fix |
|---|---|---|
| Experimental item merging tests fit against the original count instead of the simulated count. | For `36,20,18,8`, vanilla leaves `64,0,18,0` and opt-in Lithium leaves `56,0,18,8`. At a custom limit of 99, a zero-item transfer can still update age and pickup delay. Default merging was unaffected. [Vanilla](item-merge/vanilla-02/result.json), [opt-in upstream](item-merge/optin-02/result.json), [fixed](final-verify/item-merge/enabled/result.json). | [Item merge predictor](https://github.com/FurryMileon/lithium/commit/3b02d103d0d44d7eff669bfe4265158cbf1b96c5) |
| The chunk ticket cache can suppress the first request or a stronger request in an epoch. | The [nine-decision test](TicketAdmissionTest.java) calls the production method. Three wrong decisions upstream, none after the fix. We did not observe a chunk losing FULL status early in the game. | [Per-epoch ticket level](https://github.com/FurryMileon/lithium/commit/4c7dda729ddf201bfb8b82cc75227153cd5d42ac) |
| Masked list iterators can throw on a legal `next()`; the identity list skips its first visible entry and corrupts its index on rejected duplicate insertion. | Six targeted method checks now pass. [Seven other discrepancies](final-verify/lists.tsv) remain, including stale membership after `HashedReferenceList` mutations and tombstone growth. No gameplay failure claimed. [Test](CollectionCases.java), [before](collections-before.tsv). | [Masked lists](https://github.com/FurryMileon/lithium/commit/83ab1e7bc2d035a88f1f36fb8ff57b39bb68e24f) |
| A second inventory sharing a stack loses track of it when its count goes `1 → 0 → 1`. | The [direct probe](aliases/Probe.java) constructs the alias and replays failed-extraction rollback. The second inventory holds the same nonempty object but reports zero occupied slots. No survival route for creating the persistent alias was established. | Report only; distinct from the component-write fix. |

## Running the two inventory fixtures

Use Java 25 and Python 3.11+. From this directory, set `MC_LAUNCHER` to a Fabric 0.19.5 server installation containing `fabric-server-launch.jar`, its `libraries/` and the official `minecraft_server.26.3.jar`. Build each branch with `./gradlew :fabric:jar` from the repository root. The fixture takes an absolute path to the Lithium jar as its optional third argument. Without it, it runs the unmodified Mojang server. These scripts create disposable worlds, accept Mojang's EULA in the new directory, and use operator commands. Run them only if you agree to the EULA.

```sh
python3 aliases/comparator.py "$MC_LAUNCHER" /tmp/furnace-vanilla
python3 aliases/comparator.py "$MC_LAUNCHER" /tmp/furnace-fixed /path/to/parity-branch.jar
CONTENTS_PROBE=1 python3 aliases/comparator.py "$MC_LAUNCHER" /tmp/contents-vanilla
CONTENTS_PROBE=1 python3 aliases/comparator.py "$MC_LAUNCHER" /tmp/contents-fixed /path/to/component-branch.jar
```

Use a new output directory each time. Substitute an unpatched jar to see either test fail. To replay hopper timing, put the guarded branch's jar at `guarded.jar` beside this report, then run `python3 hopper-prephase/crossover.py guarded new-run` or add `--fallback` (with another run name). For the vanilla creation-order test, place the official server bundle at `be-creation/vanilla.jar` and run `python3 be-creation/race.py piston` and `python3 be-creation/race.py direct`.
