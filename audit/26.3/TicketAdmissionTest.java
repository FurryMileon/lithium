import net.caffeinemc.mods.lithium.common.world.chunk.ChunkHolderExtended;
import net.caffeinemc.mods.lithium.mixin.world.chunk_access.ChunkHolderMixin;

// Standalone, outside a Mixin classloader: java --class-path <lithium.jar> TicketAdmissionTest.java
class TicketAdmissionTest {
    record Request(long epoch, int level, boolean shouldSubmit) {}

    public static void main(String[] args) {
        ChunkHolderExtended holder = new ChunkHolderMixin();
        var requests = new Request[] {
                new Request(0, 40, true),   // First call, before the first tick
                new Request(0, 40, false),  // Duplicate
                new Request(0, 33, true),   // Upgrade to FULL
                new Request(0, 40, false),  // The stronger request covers this one
                new Request(0, 33, false),  // The weaker request must not dilute the remembered level
                new Request(1, 38, true),   // Last epoch's FULL no longer covers this request
                new Request(1, 35, true),   // Upgrade without going as far as last epoch's FULL
                new Request(1, 35, false),
                new Request(2, 35, true)    // Refresh even at the same level
        };
        int failures = 0;
        for (Request r : requests) {
            boolean actual = holder.lithium$updateLastAccessTime(r.epoch, r.level);
            if (actual != r.shouldSubmit) {
                System.err.printf("epoch %d, level %d: submit=%b, expected %b%n", r.epoch, r.level, actual, r.shouldSubmit);
                failures++;
            }
        }
        if (failures != 0) throw new AssertionError(failures + " admission decisions differ");
        System.out.println("All " + requests.length + " admission decisions match");
    }
}
