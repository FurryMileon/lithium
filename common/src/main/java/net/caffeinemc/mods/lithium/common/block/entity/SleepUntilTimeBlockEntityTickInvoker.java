package net.caffeinemc.mods.lithium.common.block.entity;

import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.entity.TickingBlockEntity;
import org.jetbrains.annotations.NotNull;

public final class SleepUntilTimeBlockEntityTickInvoker implements TickingBlockEntity {
    private final BlockEntity sleepingBlockEntity;
    private final long sleepUntilTickExclusive;
    private TickingBlockEntity delegate;
    private boolean preserveOnRebind;

    public SleepUntilTimeBlockEntityTickInvoker(BlockEntity sleepingBlockEntity, long sleepUntilTickExclusive, TickingBlockEntity delegate) {
        this.sleepingBlockEntity = sleepingBlockEntity;
        this.sleepUntilTickExclusive = sleepUntilTickExclusive;
        this.delegate = delegate;
    }

    public static void onHopperTransfer(BlockEntity receiver, long senderTickTime) {
        if (receiver instanceof SleepingBlockEntity sleeping
                && sleeping.lithium$getTickWrapper().getWrapped() instanceof SleepUntilTimeBlockEntityTickInvoker delay) {
            // A transfer from the entity phase can precede both hoppers' ticks. In that case
            // vanilla can assign 7 AND still tick the receiver, so do not insist on skipping it.
            delay.preserveOnRebind = senderTickTime == delay.sleepUntilTickExclusive - 1;
        }
    }

    public TickingBlockEntity rebind(BlockEntity owner, TickingBlockEntity newDelegate) {
        if (this.preserveOnRebind && owner == this.sleepingBlockEntity && owner.getLevel().getGameTime() < this.sleepUntilTickExclusive) {
            this.delegate = newDelegate;
            return this;
        }
        return newDelegate;
    }

    @Override
    public void tick() {
        //noinspection ConstantConditions
        long tickTime = this.sleepingBlockEntity.getLevel().getGameTime();
        if (tickTime >= this.sleepUntilTickExclusive) {
            ((SleepingBlockEntity) this.sleepingBlockEntity).setTicker(this.delegate);
            this.delegate.tick();
        }
    }

    @Override
    public boolean isRemoved() {
        return this.sleepingBlockEntity.isRemoved();
    }

    @Override
    public @NotNull BlockPos getPos() {
        return this.sleepingBlockEntity.getBlockPos();
    }

    @Override
    public @NotNull String getType() {
        //noinspection ConstantConditions
        return BuiltInRegistries.BLOCK_ENTITY_TYPE.getKey(this.sleepingBlockEntity.getType()).toString();
    }
}
