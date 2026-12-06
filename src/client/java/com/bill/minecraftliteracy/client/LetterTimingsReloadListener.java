package com.bill.minecraftliteracy.client;

import com.bill.minecraftliteracy.core.LetterTimings;
import net.minecraft.resources.Identifier;
import net.minecraft.server.packs.resources.ResourceManager;
import net.minecraft.server.packs.resources.ResourceManagerReloadListener;
import org.slf4j.Logger;

import java.io.IOException;
import java.io.Reader;
import java.util.function.Consumer;

/** Loads timings.json; without it the card simply skips the letter glow. */
public final class LetterTimingsReloadListener implements ResourceManagerReloadListener {
    static final Identifier RESOURCE_ID = Identifier.fromNamespaceAndPath(MinecraftLiteracyClient.MOD_ID, "timings.json");

    private final Consumer<LetterTimings> consumer;
    private final Logger logger;

    public LetterTimingsReloadListener(Consumer<LetterTimings> consumer, Logger logger) {
        this.consumer = consumer;
        this.logger = logger;
    }

    @Override
    public void onResourceManagerReload(ResourceManager resourceManager) {
        try (Reader reader = resourceManager.openAsReader(RESOURCE_ID)) {
            consumer.accept(LetterTimings.parse(reader));
        } catch (IOException | RuntimeException exception) {
            logger.warn("Could not load {}; cards will show without letter glow.", RESOURCE_ID, exception);
            consumer.accept(LetterTimings.empty());
        }
    }
}
