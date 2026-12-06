package com.bill.minecraftliteracy.client;

import net.minecraft.resources.Identifier;
import org.junit.jupiter.api.Test;

import java.util.Optional;
import java.util.concurrent.atomic.AtomicLong;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

final class HotbarSelectionTrackerTest {
    private static final Identifier SWORD = Identifier.parse("minecraft:iron_sword");
    private static final Identifier AXE = Identifier.parse("minecraft:iron_axe");

    private final AtomicLong clock = new AtomicLong();
    private final HotbarSelectionTracker tracker = new HotbarSelectionTracker(clock::get);

    @Test
    void initializesSilentlyAndEmitsAtTheSettleBoundary() {
        assertTrue(tracker.observe(0, item(SWORD), true).isEmpty());
        assertTrue(tracker.observe(1, item(AXE), true).isEmpty());

        clock.set(349);
        assertTrue(tracker.observe(1, item(AXE), true).isEmpty());
        clock.set(350);
        assertEquals(AXE, tracker.observe(1, item(AXE), true).orElseThrow());
        assertTrue(tracker.observe(1, item(AXE), true).isEmpty());
    }

    @Test
    void rapidScrollingReplacesThePendingSelection() {
        tracker.observe(0, item(SWORD), true);
        tracker.observe(1, item(SWORD), true);
        clock.set(200);
        tracker.observe(2, item(AXE), true);

        clock.set(549);
        assertTrue(tracker.observe(2, item(AXE), true).isEmpty());
        clock.set(550);
        assertEquals(AXE, tracker.observe(2, item(AXE), true).orElseThrow());
    }

    @Test
    void anEmptySelectedSlotStaysSilent() {
        tracker.observe(0, item(SWORD), true);
        tracker.observe(1, Optional.empty(), true);
        clock.set(500);

        assertTrue(tracker.observe(1, Optional.empty(), true).isEmpty());
    }

    @Test
    void changingAnItemWithoutChangingSlotsStaysSilent() {
        tracker.observe(0, item(SWORD), true);
        clock.set(500);

        assertTrue(tracker.observe(0, item(AXE), true).isEmpty());
    }

    @Test
    void changingTheCandidateItemCancelsThePendingSelection() {
        tracker.observe(0, item(SWORD), true);
        tracker.observe(1, item(SWORD), true);
        clock.set(200);
        tracker.observe(1, item(AXE), true);

        clock.set(1_000);
        assertTrue(tracker.observe(1, item(AXE), true).isEmpty());
    }

    @Test
    void ineligibleTicksCancelPendingAndUpdateTheBaseline() {
        tracker.observe(0, item(SWORD), true);
        tracker.observe(1, item(AXE), true);
        clock.set(200);
        tracker.observe(2, item(SWORD), false);
        clock.set(1_000);

        assertTrue(tracker.observe(2, item(SWORD), true).isEmpty());
    }

    @Test
    void resetMakesTheCurrentSelectionAQuietBaselineAgain() {
        tracker.observe(0, item(SWORD), true);
        tracker.observe(1, item(AXE), true);
        tracker.reset();
        clock.set(500);

        assertTrue(tracker.observe(1, item(AXE), true).isEmpty());
    }

    private static Optional<Identifier> item(Identifier itemId) {
        return Optional.of(itemId);
    }
}
