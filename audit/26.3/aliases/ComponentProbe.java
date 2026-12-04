import net.caffeinemc.mods.lithium.api.inventory.LithiumInventory;
import net.caffeinemc.mods.lithium.common.hopper.InventoryHelper;
import net.minecraft.SharedConstants;
import net.minecraft.core.BlockPos;
import net.minecraft.core.component.*;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.data.registries.VanillaRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.server.Bootstrap;
import net.minecraft.world.SimpleContainer;
import net.minecraft.world.inventory.AbstractContainerMenu;
import net.minecraft.world.item.*;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.entity.HopperBlockEntity;

public class ComponentProbe {
    static int mismatches;
    static void check(String label,HopperBlockEntity hopper) {
        var cache=InventoryHelper.getLithiumStackList((LithiumInventory)hopper);
        var contents=new ItemStack[hopper.getContainerSize()]; int occupied=0, full=0;
        for(int i=0;i<contents.length;i++) {
            var stack=contents[i]=hopper.getItem(i);
            if(!stack.isEmpty()) { occupied++; if(stack.getCount()>=stack.getMaxStackSize()) full++; }
        }
        int expectedSignal=AbstractContainerMenu.getRedstoneSignalFromContainer(new SimpleContainer(contents));
        int actualSignal=AbstractContainerMenu.getRedstoneSignalFromContainer(hopper);
        boolean ok=cache.getOccupiedSlots()==occupied && cache.getFullSlots()==full && actualSignal==expectedSignal;
        System.out.printf("%s: expected occ/full/signal=%d/%d/%d actual=%d/%d/%d %s%n",label,occupied,full,expectedSignal,cache.getOccupiedSlots(),cache.getFullSlots(),actualSignal,ok?"PASS":"FAIL");
        if(!ok)mismatches++;
    }
    public static void run() {
        SharedConstants.tryDetectVersion(); Bootstrap.bootStrap();
        BuiltInRegistries.DATA_COMPONENT_INITIALIZERS.build(VanillaRegistries.createWorldLookup()).forEach(p->p.apply());
        var h=new HopperBlockEntity(BlockPos.ZERO,Blocks.HOPPER.defaultBlockState());
        var other=new HopperBlockEntity(BlockPos.ZERO,Blocks.HOPPER.defaultBlockState());
        var s=new ItemStack(Items.STONE,4); h.setItem(0,s); other.setItem(4,s);
        check("prime hopper",h); check("prime other",other);
        s.set(DataComponents.MAX_STACK_SIZE,4);
        check("set cap 4",h); check("same-identity subscriber at different slot",other);
        s.set(DataComponents.CUSTOM_NAME,Component.literal("cache test")); check("ordinary component leaves fullness unchanged",h);
        s.remove(DataComponents.MAX_STACK_SIZE); check("removed cap",h);
        var map=(PatchedDataComponentMap)s.getComponents();
        var p=DataComponentPatch.builder().set(DataComponents.MAX_STACK_SIZE,16).build();
        map.applyPatch(p); check("bulk patch cap 16",h);
        map.restorePatch(DataComponentPatch.builder().set(DataComponents.MAX_STACK_SIZE,4).build()); check("restore cap 4",h);
        map.clearPatch(); check("clear cap override",h);
        s.applyComponents(DataComponentMap.builder().set(DataComponents.MAX_STACK_SIZE,4).build());
        s.shrink(1); check("count change before first fullness query",h);
        s.set(DataComponents.MAX_STACK_SIZE,3); h.setItem(0,ItemStack.EMPTY);
        check("slot removed before first fullness query",h); check("shared stack retained by other slot",other);
        if (mismatches!=0) throw new AssertionError(mismatches+" inventory cache mismatches");
    }
}
