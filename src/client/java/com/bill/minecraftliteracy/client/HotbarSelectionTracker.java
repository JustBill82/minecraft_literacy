package com.bill.minecraftliteracy.client;

import net.minecraft.resources.Identifier;

import java.util.Objects;
import java.util.Optional;
import java.util.function.LongSupplier;

final class HotbarSelectionTracker {
    static final long SETTLE_MILLIS = 350;

    private final LongSupplier clockMillis;
    private boolean initialized;
    private int observedSlot;
    private PendingSelection pending;

    HotbarSelectionTracker(LongSupplier clockMillis) {
        this.clockMillis = Objects.requireNonNull(clockMillis, "clockMillis");
    }

    Optional<Identifier> observe(int selectedSlot, Optional<Identifier> selectedItemId, boolean eligible) {
        Objects.requireNonNull(selectedItemId, "selectedItemId");
        long now = clockMillis.getAsLong();

        if (!initialized) {
            initialized = true;
            observedSlot = selectedSlot;
            return Optional.empty();
        }

        if (!eligible) {
            observedSlot = selectedSlot;
            pending = null;
            return Optional.empty();
        }

        if (selectedSlot != observedSlot) {
            observedSlot = selectedSlot;
            pending = selectedItemId
                    .map(itemId -> new PendingSelection(itemId, now))
                    .orElse(null);
            return Optional.empty();
        }

        if (pending == null) {
            return Optional.empty();
        }

        if (!selectedItemId.equals(Optional.of(pending.itemId()))) {
            pending = null;
            return Optional.empty();
        }

        if (now - pending.startedAtMillis() < SETTLE_MILLIS) {
            return Optional.empty();
        }

        Identifier settledItemId = pending.itemId();
        pending = null;
        return Optional.of(settledItemId);
    }

    void reset() {
        initialized = false;
        pending = null;
    }

    private record PendingSelection(Identifier itemId, long startedAtMillis) {
    }
}
