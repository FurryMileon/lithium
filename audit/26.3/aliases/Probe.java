import net.caffeinemc.mods.lithium.api.inventory.LithiumInventory;
import net.caffeinemc.mods.lithium.common.hopper.*;
import net.minecraft.SharedConstants;
import net.minecraft.core.BlockPos;
import net.minecraft.core.component.DataComponents;
import net.minecraft.server.Bootstrap;
import net.minecraft.world.*;
import net.minecraft.world.inventory.AbstractContainerMenu;
import net.minecraft.world.item.*;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.entity.*;

public class Probe {
    static ItemStack stone(int count, int max) {
        ItemStack s = new ItemStack(Items.STONE, count);
        if (max != 64) s.set(DataComponents.MAX_STACK_SIZE, max);
        return s;
    }
    static LithiumStackList list(Container c) { return InventoryHelper.getLithiumStackList((LithiumInventory)c); }
    static int mismatches;
    static void vector(String name, Container src, CompoundContainer parent, int globalSlot) {
        Container measured = parent == null ? src : parent;
        SimpleContainer copy = new SimpleContainer(measured.getContainerSize()); // not a LithiumInventory: genuinely vanilla signal code
        for (int i=0;i<copy.getContainerSize();i++) copy.setItem(i, measured.getItem(i).copy());
        int before=AbstractContainerMenu.getRedstoneSignalFromContainer(copy);
        copy.getItem(globalSlot).shrink(1);
        int after=AbstractContainerMenu.getRedstoneSignalFromContainer(copy);
        var pattern=HopperHelper.determineComparatorUpdatePattern(src,list(src),parent,parent==null?null:(LithiumDoubleStackList)list(parent));
        var expected=before==after?ComparatorUpdatePattern.UPDATE:ComparatorUpdatePattern.DECREMENT_UPDATE_INCREMENT_UPDATE;
        System.out.printf("%s: real vanilla signal %d -> %d; pattern=%s expected=%s %s%n",name,before,after,pattern,expected,pattern==expected?"PASS":"FAIL");
        if (pattern != expected) mismatches++;
    }
    static void alias() {
        var source = new ChestBlockEntity(BlockPos.ZERO,Blocks.CHEST.defaultBlockState());
        var other = new HopperBlockEntity(BlockPos.ZERO,Blocks.HOPPER.defaultBlockState());
        var a=list(source); var b=list(other);
        ItemStack shared=stone(2,64);
        source.setItem(0,shared); other.setItem(3,shared); // deliberately establish the precondition; this is NOT a survival recipe
        long am=a.getModCount(), bm=b.getModCount(); shared.shrink(1);
        System.out.printf("positive shrink listeners: source=%s other=%s%n",a.getModCount()>am,b.getModCount()>bm);
        if(a.getModCount()<=am || b.getModCount()<=bm) throw new AssertionError("ordinary shared-stack update missed");
        // Exact vanilla failed tryTakeInItemFromSlot restore branch including its real source.removeItem and setItem.
        int old=shared.getCount(); source.removeItem(0,1); shared.setCount(old);
        if(old==1) source.setItem(0,shared);
        System.out.printf("alias rollback: same object=%s, source occupied=%d; other actual empty=%s cached occupied=%d%n",source.getItem(0)==other.getItem(3),a.getOccupiedSlots(),other.isEmpty(),b.getOccupiedSlots());
    }
    public static void run() {
        SharedConstants.tryDetectVersion(); Bootstrap.bootStrap();
        var registries = net.minecraft.data.registries.VanillaRegistries.createWorldLookup();
        net.minecraft.core.registries.BuiltInRegistries.DATA_COMPONENT_INITIALIZERS.build(registries).forEach(p -> p.apply());
        var f=new FurnaceBlockEntity(BlockPos.ZERO,Blocks.FURNACE.defaultBlockState());
        f.setItem(0,stone(64,64)); f.setItem(1,stone(64,64)); f.setItem(2,stone(2,7));
        vector("furnace seven",f,null,2);
        f.setItem(1,stone(3,64)); f.setItem(2,stone(2,64)); vector("ordinary threshold",f,null,2);
        var b=new BrewingStandBlockEntity(BlockPos.ZERO,Blocks.BREWING_STAND.defaultBlockState());
        b.setItem(0,stone(3,4)); b.setItem(3,stone(2,7)); b.setItem(4,stone(64,64));
        vector("inaccessible fractional suffix after dyadic candidate",b,null,0);
        var c1=new ChestBlockEntity(BlockPos.ZERO,Blocks.CHEST.defaultBlockState()); var c2=new ChestBlockEntity(BlockPos.ZERO,Blocks.CHEST.defaultBlockState());
        for (int i=0;i<3;i++) c1.setItem(i,stone(64,64));
        c2.setItem(0,stone(19,21));
        var dc=(CompoundContainer)HopperHelper.replaceDoubleInventory(new CompoundContainer(c1,c2));
        vector("second half",c2,dc,27);
        c1.setItem(3,stone(48,64)); c2.setItem(0,stone(1,7));
        vector("second half offset control",c2,dc,27);
        alias();
        if (mismatches != 0) throw new AssertionError(mismatches + " comparator pattern mismatches");
    }
}
