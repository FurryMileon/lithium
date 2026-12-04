package net.caffeinemc.mods.lithium.common.entity.item;

import net.caffeinemc.mods.lithium.mixin.util.accessors.ItemEntityAccessor;
import net.minecraft.util.AbortableIterationConsumer;
import net.minecraft.util.Continuation;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.phys.AABB;

import java.util.ArrayList;
import java.util.Objects;
import java.util.function.Predicate;

/**
 * This LazyIterationConsumer collects item entities that the searching item entity can merge with.
 * The merging operation itself is NOT performed, as this would cause ConcurrentModificationException.
 * Instead, the merging operations are simulated to determine a list of item entities the merging operation
 * will be successful with.
 */
public class ItemEntityLazyIterationConsumer implements AbortableIterationConsumer<ItemEntity> {
    private final ItemStack stack;
    private final AABB box;
    private final Predicate<ItemEntity> predicate;
    private final ArrayList<ItemEntity> mergeEntities;
    private final ItemEntity searchingEntity;
    private int adjustedStackCount;

    public ItemEntityLazyIterationConsumer(ItemEntity searchingEntity, AABB box, Predicate<ItemEntity> predicate) {
        this.searchingEntity = searchingEntity;
        this.box = box;
        this.predicate = predicate;
        this.mergeEntities = new ArrayList<>();
        this.stack = this.searchingEntity.getItem();
        this.adjustedStackCount = this.stack.getCount();
    }

    public ArrayList<ItemEntity> getMergeEntities() {
        return this.mergeEntities;
    }

    @Override
    public Continuation accept(ItemEntity otherItemEntity) {
        if (!this.box.intersects(otherItemEntity.getBoundingBox()) || !this.predicate.test(otherItemEntity)) {
            return Continuation.CONTINUE;
        }
        //We have to finish the iteration of the entity lists before we can start modifying or removing the entities.
        // This is why we dry-run the merging operation, and then only actually merge later.

        int receivedItemCount = predictReceivedItemCount(this.searchingEntity, this.stack, this.adjustedStackCount, otherItemEntity);
        if (receivedItemCount != 0) {
            //The item entity can be merged, so add it to the list of entities to merge with and adjust the stack count.
            this.mergeEntities.add(otherItemEntity);
            this.adjustedStackCount += receivedItemCount;

            if (this.adjustedStackCount <= 0 || this.adjustedStackCount >= this.stack.getMaxStackSize()) {
                return Continuation.ABORT;
            }
        }

        return Continuation.CONTINUE;
    }

    // ItemEntity.tryToMerge, using the count after the previously accepted merges.
    private static int predictReceivedItemCount(ItemEntity thisEntity, ItemStack thisStack, int adjustedStackCount, ItemEntity otherEntity) {
        ItemStack otherStack = otherEntity.getItem();
        int otherCount = otherStack.getCount();
        if (adjustedStackCount + otherCount > otherStack.getMaxStackSize()
                || !ItemStack.isSameItemSameComponents(thisStack, otherStack)
                || !Objects.equals(((ItemEntityAccessor) thisEntity).lithium$getOwner(), ((ItemEntityAccessor) otherEntity).lithium$getOwner())) {
            return 0;
        }
        // For stack limits <= 64 the entire smaller stack moves; on a tie the searching entity is removed.
        return otherCount < adjustedStackCount ? otherCount : -adjustedStackCount;
    }
}
