package com.bill.minecraftliteracy.client;

import net.minecraft.core.BlockPos;
import net.minecraft.world.item.Item;
import net.minecraft.world.level.block.state.BlockState;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Function;

/** Checks only positions implicated by item-use callbacks, once at the end of the client tick. */
final class PlacementObservationTracker {
    private static final int MAX_PENDING = 32;
    private final Map<BlockPos, Attempt> pending = new LinkedHashMap<>();

    void expect(BlockPos position, BlockState before, Item item) {
        if (pending.size() >= MAX_PENDING) {
            pending.remove(pending.keySet().iterator().next());
        }
        pending.putIfAbsent(position.immutable(), new Attempt(before, item));
    }

    List<BlockState> drain(Function<BlockPos, BlockState> states) {
        List<BlockState> placed = pending.entrySet().stream()
                .map(entry -> {
                    BlockState after = states.apply(entry.getKey());
                    Attempt attempt = entry.getValue();
                    return !after.equals(attempt.before()) && !after.isAir()
                            && after.getBlock().asItem() == attempt.item() ? after : null;
                })
                .filter(java.util.Objects::nonNull)
                .toList();
        pending.clear(); // Failed placements are also consumed, never retried on an unrelated change.
        return placed;
    }

    void reset() {
        pending.clear();
    }

    private record Attempt(BlockState before, Item item) { }
}
