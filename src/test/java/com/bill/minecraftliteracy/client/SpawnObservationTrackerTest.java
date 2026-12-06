package com.bill.minecraftliteracy.client;

import net.minecraft.resources.Identifier;
import net.minecraft.world.phys.Vec3;
import org.junit.jupiter.api.Test;

import java.util.Optional;
import java.util.concurrent.atomic.AtomicLong;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

final class SpawnObservationTrackerTest {
    private static final Identifier ZOMBIE = Identifier.parse("minecraft:zombie");
    private static final Identifier COW = Identifier.parse("minecraft:cow");

    private final AtomicLong clock = new AtomicLong();
    private final SpawnObservationTracker tracker = new SpawnObservationTracker(clock::get);

    @Test
    void passiveObservationsStaySilent() {
        assertTrue(tracker.observe(ZOMBIE, Vec3.ZERO).isEmpty());
    }

    @Test
    void matchingTypeNearbyAndWithinWindowEmitsOnlyOnce() {
        tracker.expect(ZOMBIE, Vec3.ZERO);

        clock.set(1_999);
        assertEquals(Optional.of(ZOMBIE), tracker.observe(ZOMBIE, new Vec3(3.0, 0.0, 0.0)));
        assertTrue(tracker.observe(ZOMBIE, Vec3.ZERO).isEmpty());
    }

    @Test
    void wrongTypeAndFarObservationDoNotConsumeAttempt() {
        tracker.expect(ZOMBIE, Vec3.ZERO);

        assertTrue(tracker.observe(COW, Vec3.ZERO).isEmpty());
        assertTrue(tracker.observe(ZOMBIE, new Vec3(3.1, 0.0, 0.0)).isEmpty());
        assertEquals(Optional.of(ZOMBIE), tracker.observe(ZOMBIE, new Vec3(1.0, 1.0, 1.0)));
    }

    @Test
    void attemptExpiresAtTwoSeconds() {
        tracker.expect(ZOMBIE, Vec3.ZERO);

        clock.set(SpawnObservationTracker.WINDOW_MILLIS);
        assertTrue(tracker.observe(ZOMBIE, Vec3.ZERO).isEmpty());
    }

    @Test
    void resetDiscardsPendingAttempts() {
        tracker.expect(ZOMBIE, Vec3.ZERO);
        tracker.reset();

        assertTrue(tracker.observe(ZOMBIE, Vec3.ZERO).isEmpty());
    }

    @Test
    void multipleAttemptsCanBeConsumedIndependently() {
        tracker.expect(ZOMBIE, Vec3.ZERO);
        tracker.expect(COW, new Vec3(10.0, 0.0, 0.0));

        assertEquals(Optional.of(COW), tracker.observe(COW, new Vec3(10.0, 0.0, 0.0)));
        assertEquals(Optional.of(ZOMBIE), tracker.observe(ZOMBIE, Vec3.ZERO));
    }

    @Test
    void boundedPendingAttemptsDropTheOldest() {
        for (int i = 0; i < SpawnObservationTracker.MAX_PENDING + 1; i++) {
            tracker.expect(Identifier.parse("minecraft:test_" + i), new Vec3(i, 0.0, 0.0));
        }

        assertTrue(tracker.observe(Identifier.parse("minecraft:test_0"), Vec3.ZERO).isEmpty());
        assertEquals(
                Optional.of(Identifier.parse("minecraft:test_1")),
                tracker.observe(Identifier.parse("minecraft:test_1"), new Vec3(1.0, 0.0, 0.0))
        );
    }
}
