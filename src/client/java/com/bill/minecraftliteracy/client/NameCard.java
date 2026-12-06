package com.bill.minecraftliteracy.client;

import com.bill.minecraftliteracy.core.ExposureManager;
import com.bill.minecraftliteracy.core.VocabularyCatalog;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.minecraft.client.Minecraft;

import java.util.Locale;
import java.util.function.LongSupplier;
import java.util.function.Supplier;

/** Shows his name once, a few seconds after he joins a world and is back in play. */
public final class NameCard implements ClientTickEvents.EndTick {
    static final long DELAY_MILLIS = 3_000;

    private final Supplier<VocabularyCatalog> catalog;
    private final ExposureManager exposures;
    private final LiteracyAudioPlayer audio;
    private final String conceptId;
    private final LongSupplier clock;
    private long joinedAt = -1;

    public NameCard(Supplier<VocabularyCatalog> catalog, ExposureManager exposures, LiteracyAudioPlayer audio,
                    String conceptId, LongSupplier clock) {
        this.catalog = catalog;
        this.exposures = exposures;
        this.audio = audio;
        this.conceptId = conceptId.toLowerCase(Locale.ROOT);
        this.clock = clock;
    }

    public void joined() {
        joinedAt = conceptId.isEmpty() ? -1 : clock.getAsLong();
    }

    @Override
    public void onEndTick(Minecraft client) {
        if (joinedAt < 0 || client.player == null || client.gui.screen() != null
                || clock.getAsLong() - joinedAt < DELAY_MILLIS) {
            return;
        }
        joinedAt = -1;
        catalog.get().byId(conceptId).ifPresent(concept -> {
            if (exposures.tryExpose(concept)) {
                audio.play(concept);
            }
        });
    }
}
