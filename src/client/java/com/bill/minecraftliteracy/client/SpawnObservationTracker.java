package com.bill.minecraftliteracy.client;

import net.minecraft.resources.Identifier;
import net.minecraft.world.phys.Vec3;

import java.util.ArrayDeque;
import java.util.Optional;
import java.util.function.LongSupplier;

/** Correlates an intentional egg use with a newly received nearby entity, never existing mobs. */
final class SpawnObservationTracker {
    static final long WINDOW_MILLIS = 2_000;
    static final int MAX_PENDING = 32;
    private final LongSupplier clock;
    private final ArrayDeque<Attempt> pending = new ArrayDeque<>();

    SpawnObservationTracker(LongSupplier clock) {
        this.clock = clock;
    }

    void expect(Identifier type, Vec3 position) {
        expire();
        if (pending.size() == MAX_PENDING) {
            pending.removeFirst();
        }
        pending.addLast(new Attempt(type, position, clock.getAsLong()));
    }

    Optional<Identifier> observe(Identifier type, Vec3 position) {
        expire();
        var iterator = pending.iterator();
        while (iterator.hasNext()) {
            Attempt attempt = iterator.next();
            if (attempt.type().equals(type) && attempt.position().distanceToSqr(position) <= 9.0) {
                iterator.remove(); // Consume before exposure: suppression must never replay this spawn.
                return Optional.of(type);
            }
        }
        return Optional.empty();
    }

    void expire() {
        long now = clock.getAsLong();
        pending.removeIf(attempt -> now - attempt.startedAt() >= WINDOW_MILLIS);
    }

    void reset() {
        pending.clear();
    }

    private record Attempt(Identifier type, Vec3 position, long startedAt) { }
}
