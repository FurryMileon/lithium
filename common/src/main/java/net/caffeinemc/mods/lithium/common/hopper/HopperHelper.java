package net.caffeinemc.mods.lithium.common.hopper;

import net.caffeinemc.mods.lithium.api.inventory.LithiumTransferConditionInventory;
import net.caffeinemc.mods.lithium.common.util.DirectionConstants;
import net.caffeinemc.mods.lithium.common.world.WorldHelper;
import net.caffeinemc.mods.lithium.common.world.blockentity.BlockEntityGetter;
import net.caffeinemc.mods.lithium.mixin.block.hopper.CompoundContainerAccessor;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.util.Mth;
import net.minecraft.world.CompoundContainer;
import net.minecraft.world.Container;
import net.minecraft.world.WorldlyContainer;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.entity.BaseContainerBlockEntity;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.entity.HopperBlockEntity;
import net.minecraft.world.level.chunk.LevelChunk;
import org.jetbrains.annotations.Nullable;

import java.util.BitSet;
import java.util.Map;

public class HopperHelper {

    public static boolean tryMoveSingleItem(Container to, ItemStack stack, @Nullable Direction fromDirection) {
        ItemStack transferChecker;
        if (((LithiumTransferConditionInventory) to).lithium$itemInsertionTestRequiresStackSize1() && stack.getCount() > 1) {
            transferChecker = stack.copy();
            transferChecker.setCount(1);
        } else {
            transferChecker = stack;
        }

        WorldlyContainer toSided = to instanceof WorldlyContainer ? ((WorldlyContainer) to) : null;
        if (toSided != null && fromDirection != null) {
            int[] slots = toSided.getSlotsForFace(fromDirection);

            for(int slotIndex = 0; slotIndex < slots.length; ++slotIndex) {
                if (tryMoveSingleItem(to, toSided, stack, transferChecker, slots[slotIndex], fromDirection)) {
                    return true; //caller needs to take the item from the original inventory and call to.markDirty()
                }
            }
        } else {
            int j = to.getContainerSize();
            for(int slot = 0; slot < j; ++slot) {
                if (tryMoveSingleItem(to, toSided, stack, transferChecker, slot, fromDirection)) {
                    return true; //caller needs to take the item from the original inventory and call to.markDirty()
                }
            }
        }
        return false;
    }

    public static boolean tryMoveSingleItem(Container to, @Nullable WorldlyContainer toSided, ItemStack transferStack, ItemStack transferChecker, int targetSlot, @Nullable Direction fromDirection) {
        ItemStack toStack = to.getItem(targetSlot);
        if (to.canPlaceItem(targetSlot, transferChecker) && (toSided == null || toSided.canPlaceItemThroughFace(targetSlot, transferChecker, fromDirection))) {
            int toCount;
            if (toStack.isEmpty()) {
                ItemStack singleItem = transferStack.split(1);
                to.setItem(targetSlot, singleItem);
                return true; //caller needs to call to.markDirty()
            } else if (toStack.getMaxStackSize() > (toCount = toStack.getCount()) && to.getMaxStackSize() > toCount && ItemStack.isSameItemSameComponents(toStack, transferStack)) {
                transferStack.shrink(1);
                toStack.grow(1);
                return true; //caller needs to call to.markDirty()
            }
        }
        return false;
    }

    private static final double[] COMPARATOR_RECIPROCALS = createComparatorReciprocals();

    private static double[] createComparatorReciprocals() {
        double[] reciprocals = new double[100];
        for (int i = 1; i < reciprocals.length; i++) {
            reciprocals[i] = 1.0 / i;
        }
        return reciprocals;
    }

    private static float getComparatorContribution(int count, int maxStackSize) {
        // Round count to float before the wider multiplication, as vanilla does before division.
        // For each vanilla limit 1..99 this rounds to exactly the same float quotient.
        // Other limits use direct division in the same algorithm, never inventory resumming.
        float numerator = (float) count;
        return maxStackSize > 0 && maxStackSize < COMPARATOR_RECIPROCALS.length
                ? (float) (numerator * COMPARATOR_RECIPROCALS[maxStackSize])
                : numerator / (float) maxStackSize;
    }

    private static int getComparatorSignal(float weight, int size) {
        // [VanillaCopy] AbstractContainerMenu#getRedstoneSignalFromContainer: same float average.
        // Real positive container sums divided by their size stay normal, so the
        // reciprocal also rounds exactly for sizes 1..99. Keep this float boundary.
        float average = size > 0 && size < COMPARATOR_RECIPROCALS.length
                ? (float) ((double) weight * COMPARATOR_RECIPROCALS[size])
                : weight / (float) size;
        return Mth.lerpDiscrete(average, 0, 15);
    }

    public static ComparatorUpdatePattern determineComparatorUpdatePattern(Container from, LithiumStackList fromStackList, @Nullable CompoundContainer parentInventory, @Nullable LithiumDoubleStackList parentStackList) {
        if ((from instanceof HopperBlockEntity) || !(from instanceof BaseContainerBlockEntity)) {
            return ComparatorUpdatePattern.NO_UPDATE;
        }

        Container measuredContainer = parentInventory != null ? parentInventory : from;
        LithiumStackList measuredStackList = parentStackList != null ? parentStackList : fromStackList;
        int measuredSize = measuredContainer.getContainerSize();
        int fromSize = from.getContainerSize();
        int fromOffset = 0;
        if (parentInventory != null) {
            CompoundContainerAccessor halves = (CompoundContainerAccessor) parentInventory;
            if (from == halves.getSecond()) {
                fromOffset = halves.getFirst().getContainerSize();
            } else {
                assert from == halves.getFirst();
            }
        }

        WorldlyContainer sidedInventory = from instanceof WorldlyContainer ? (WorldlyContainer) from : null;
        long potentialSlots = 0L;
        BitSet additionalPotentialSlots = null;
        int firstEligibleIndex = -1;
        if (sidedInventory != null) {
            // Find the first allowed extraction in the supplied order (furnace: {2, 1}).
            // Later candidates are only marked here; test their pure predicates using
            // stacks already read by the summation loop. A stable snapshot is required.
            for (int fromSlot : sidedInventory.getSlotsForFace(Direction.DOWN)) {
                if (firstEligibleIndex < 0) {
                    ItemStack stack = fromStackList.get(fromSlot);
                    if (stack.isEmpty() || !sidedInventory.canTakeItemThroughFace(fromSlot, stack, Direction.DOWN)) {
                        continue;
                    }
                    firstEligibleIndex = fromOffset + fromSlot;
                }
                if (fromSlot < Long.SIZE) {
                    potentialSlots |= 1L << fromSlot;
                } else {
                    // Only unusually large modded sided inventories need a temporary bit set.
                    // Vanilla uses the local long above and allocates nothing per call.
                    if (additionalPotentialSlots == null) {
                        additionalPotentialSlots = new BitSet();
                    }
                    additionalPotentialSlots.set(fromSlot);
                }
            }
            if (firstEligibleIndex < 0) {
                return ComparatorUpdatePattern.NO_UPDATE;
            }
        }

        // Adding a fixed nonnegative float is monotone. Propagating the minimum
        // of all single-removal histories therefore preserves its exact vanilla
        // rounded value; keep the first extraction history separately for the pattern.
        float prefix = 0.0F;
        float minimum = Float.POSITIVE_INFINITY;
        float first = Float.POSITIVE_INFINITY;
        for (int slot = 0; slot < measuredSize; slot++) {
            ItemStack stack = measuredStackList.get(slot);
            if (stack.isEmpty()) {
                continue;
            }
            int count = stack.getCount();
            int maxStackSize = measuredContainer.getMaxStackSize(stack);
            float weight = getComparatorContribution(count, maxStackSize);
            minimum += weight;
            first += weight;

            int localSlot = slot - fromOffset;
            boolean eligible = localSlot >= 0 && localSlot < fromSize;
            if (eligible && sidedInventory != null) {
                eligible = localSlot < Long.SIZE ? (potentialSlots & (1L << localSlot)) != 0
                        : additionalPotentialSlots != null && additionalPotentialSlots.get(localSlot);
                if (eligible && slot != firstEligibleIndex) {
                    eligible = sidedInventory.canTakeItemThroughFace(localSlot, stack, Direction.DOWN);
                }
            }
            if (eligible) {
                if (firstEligibleIndex < 0) {
                    firstEligibleIndex = slot;
                }
                // Materialize the float quotient before adding; do not fuse the wider product.
                float reducedWeight = getComparatorContribution(count - 1, maxStackSize);
                float candidate = prefix + reducedWeight;
                if (candidate < minimum) {
                    minimum = candidate;
                }
                if (slot == firstEligibleIndex) {
                    first = candidate;
                }
            }
            prefix += weight;
        }

        if (firstEligibleIndex < 0) {
            return ComparatorUpdatePattern.NO_UPDATE;
        }
        int originalSignal = getComparatorSignal(prefix, measuredSize);
        if (getComparatorSignal(minimum, measuredSize) == originalSignal) {
            return ComparatorUpdatePattern.UPDATE;
        }
        if (first == minimum || getComparatorSignal(first, measuredSize) != originalSignal) {
            return ComparatorUpdatePattern.DECREMENT_UPDATE_INCREMENT_UPDATE;
        }
        return ComparatorUpdatePattern.UPDATE_DECREMENT_UPDATE_INCREMENT_UPDATE;
    }

    public static Container replaceDoubleInventory(Container blockInventory) {
        if (blockInventory instanceof CompoundContainer doubleInventory) {
            doubleInventory = LithiumDoubleInventory.getLithiumInventory(doubleInventory);
            if (doubleInventory != null) {
                return doubleInventory;
            }
        }
        return blockInventory;
    }

    public static void updateHopperOnUpdateSuppression(Level level, BlockPos pos, int flags, LevelChunk worldChunk, boolean stateChange) {
        if ((flags & Block.UPDATE_NEIGHBORS) == 0 && stateChange) {
            //No block updates were sent. We need to update nearby hoppers to avoid outdated inventory caches being used

            //Small performance improvement when getting block entities within the same chunk.
            Map<BlockPos, BlockEntity> blockEntities = WorldHelper.areNeighborsWithinSameChunk(pos) ? worldChunk.getBlockEntities() : null;
            if (blockEntities == null || !blockEntities.isEmpty()) {
                for (Direction direction : DirectionConstants.ALL) {
                    BlockPos offsetPos = pos.relative(direction);
                    //Directly get the block entity instead of getting the block state first. Maybe that is faster, maybe not.
                    BlockEntity hopper = blockEntities != null ? blockEntities.get(offsetPos) : ((BlockEntityGetter) level).lithium$getLoadedExistingBlockEntity(offsetPos);
                    if (hopper instanceof UpdateReceiver updateReceiver) {
                        updateReceiver.lithium$invalidateCacheOnNeighborUpdate(direction == Direction.DOWN);
                    }
                }
            }
        }
    }
}
