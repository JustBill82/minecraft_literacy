package com.bill.minecraftliteracy.client;

import net.minecraft.SharedConstants;
import net.minecraft.core.BlockPos;
import net.minecraft.server.Bootstrap;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.SlabBlock;
import net.minecraft.world.level.block.state.properties.SlabType;
import net.minecraft.world.level.block.state.BlockState;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

final class PlacementObservationTrackerTest {
    private static final BlockPos POSITION = new BlockPos(4, 64, 4);

    @BeforeAll
    static void bootstrapMinecraft() {
        SharedConstants.tryDetectVersion();
        Bootstrap.bootStrap();
    }

    @Test
    void airToOakFenceWithTheMatchingItemAcceptsActualState() {
        PlacementObservationTracker tracker = new PlacementObservationTracker();
        tracker.expect(POSITION, Blocks.AIR.defaultBlockState(), Items.OAK_FENCE);
        BlockState placed = Blocks.OAK_FENCE.defaultBlockState();

        assertEquals(List.of(placed), tracker.drain(ignored -> placed));
    }

    @Test
    void unchangedStateIsConsumedWithoutPlacement() {
        PlacementObservationTracker tracker = new PlacementObservationTracker();
        BlockState before = Blocks.AIR.defaultBlockState();
        tracker.expect(POSITION, before, Items.OAK_FENCE);

        assertTrue(tracker.drain(ignored -> before).isEmpty());
        assertTrue(tracker.drain(ignored -> Blocks.OAK_FENCE.defaultBlockState()).isEmpty());
    }

    @Test
    void differentBlockItemIsRejected() {
        PlacementObservationTracker tracker = new PlacementObservationTracker();
        tracker.expect(POSITION, Blocks.AIR.defaultBlockState(), Items.OAK_PLANKS);

        assertTrue(tracker.drain(ignored -> Blocks.OAK_FENCE.defaultBlockState()).isEmpty());
    }

    @Test
    void changedSlabStateWithMatchingItemAcceptsPlacement() {
        PlacementObservationTracker tracker = new PlacementObservationTracker();
        BlockState before = Blocks.OAK_SLAB.defaultBlockState();
        BlockState placed = before.setValue(SlabBlock.TYPE, SlabType.DOUBLE);
        tracker.expect(POSITION, before, Items.OAK_SLAB);

        assertEquals(List.of(placed), tracker.drain(ignored -> placed));
    }

    @Test
    void drainConsumesAcceptedObservationOnce() {
        PlacementObservationTracker tracker = new PlacementObservationTracker();
        tracker.expect(POSITION, Blocks.AIR.defaultBlockState(), Items.OAK_FENCE);

        assertEquals(List.of(Blocks.OAK_FENCE.defaultBlockState()),
                tracker.drain(ignored -> Blocks.OAK_FENCE.defaultBlockState()));
        assertTrue(tracker.drain(ignored -> Blocks.OAK_FENCE.defaultBlockState()).isEmpty());
    }

    @Test
    void resetDiscardsPendingObservation() {
        PlacementObservationTracker tracker = new PlacementObservationTracker();
        tracker.expect(POSITION, Blocks.AIR.defaultBlockState(), Items.OAK_FENCE);
        tracker.reset();

        assertTrue(tracker.drain(ignored -> Blocks.OAK_FENCE.defaultBlockState()).isEmpty());
    }
}
