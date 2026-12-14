package net.caffeinemc.mods.lithium.common.world.chunk;

import java.util.Arrays;

/**
 * Only idle arrays are cached. A nested operation cannot see its caller's array, and a failed operation
 * can simply discard its scratch. Never put the backing storage of a packed result here.
 */
public final class PaletteScratch {
    private static final ThreadLocal<PaletteScratch> LOCAL = ThreadLocal.withInitial(PaletteScratch::new);
    private static final int MAX_LOCAL_SIZE = 1 << 8;

    // 33 slots keep the 32/64/128/256-entry remaps out of slots 1..16 used by small palettes.
    // At most 16 KiB of table data per thread, separate from the two index buffers.
    private final short[][] tables = new short[33][];
    private short[] blockIndices;
    private short[] biomeIndices;

    private PaletteScratch() {
    }

    public static PaletteScratch get() {
        return LOCAL.get();
    }

    public short[] takeTable(int size) {
        if (size <= MAX_LOCAL_SIZE) {
            int slot = size % this.tables.length;
            short[] table = this.tables[slot];
            // The random tick counter iterates the full array, including unused palette entries.
            if (table != null && table.length == size) {
                this.tables[slot] = null;
                Arrays.fill(table, (short) 0);
                return table;
            }
        }
        return new short[size];
    }

    public void returnTable(short[] table) {
        if (table.length <= MAX_LOCAL_SIZE) {
            this.tables[table.length % this.tables.length] = table;
        }
    }

    // Compaction overwrites every index, so these arrays do not need clearing.
    public short[] takeIndices(int size) {
        short[] indices = null;
        if (size == 4096) {
            indices = this.blockIndices;
            this.blockIndices = null;
        } else if (size == 64) {
            indices = this.biomeIndices;
            this.biomeIndices = null;
        }
        return indices != null ? indices : new short[size];
    }

    public void returnIndices(short[] indices) {
        if (indices.length == 4096) {
            this.blockIndices = indices;
        } else if (indices.length == 64) {
            this.biomeIndices = indices;
        }
    }
}
