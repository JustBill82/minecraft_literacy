package com.bill.minecraftliteracy.client;

import com.bill.minecraftliteracy.core.TriggerKey;
import com.bill.minecraftliteracy.core.TriggerType;
import com.bill.minecraftliteracy.core.VocabularyCatalog;
import com.bill.minecraftliteracy.core.VocabularyFormatException;
import com.bill.minecraftliteracy.core.VocabularyParser;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
import net.minecraft.server.packs.resources.ResourceManager;
import net.minecraft.server.packs.resources.ResourceManagerReloadListener;
import org.slf4j.Logger;

import java.io.IOException;
import java.io.Reader;
import java.util.Objects;
import java.util.function.Consumer;

public final class VocabularyReloadListener implements ResourceManagerReloadListener {
    public static final Identifier RESOURCE_ID = Identifier.fromNamespaceAndPath(
            MinecraftLiteracyClient.MOD_ID,
            "vocabulary.json"
    );

    private final Consumer<VocabularyCatalog> catalogConsumer;
    private final Logger logger;

    public VocabularyReloadListener(Consumer<VocabularyCatalog> catalogConsumer, Logger logger) {
        this.catalogConsumer = Objects.requireNonNull(catalogConsumer, "catalogConsumer");
        this.logger = Objects.requireNonNull(logger, "logger");
    }

    @Override
    public void onResourceManagerReload(ResourceManager resourceManager) {
        try (Reader reader = resourceManager.openAsReader(RESOURCE_ID)) {
            VocabularyCatalog catalog = VocabularyParser.parse(reader);
            validateRegistryIds(catalog);
            catalogConsumer.accept(catalog);
            logger.info("Loaded {} literacy concepts", catalog.concepts().size());
        } catch (IOException | RuntimeException exception) {
            logger.error(
                    "Could not load {}. Keeping the last valid literacy vocabulary.",
                    RESOURCE_ID,
                    exception
            );
        }
    }

    static void validateRegistryIds(VocabularyCatalog catalog) {
        for (TriggerKey key : catalog.triggerKeys()) {
            switch (key.type()) {
                case ATTACK_BLOCK, PLACE_BLOCK -> {
                    if (!BuiltInRegistries.BLOCK.containsKey(key.registryId())) {
                        throw new VocabularyFormatException("Unknown block registry id: " + key.registryId());
                    }
                }
                case ATTACK_ENTITY, SPAWN_ENTITY, USE_ENTITY -> {
                    if (!BuiltInRegistries.ENTITY_TYPE.containsKey(key.registryId())) {
                        throw new VocabularyFormatException("Unknown entity registry id: " + key.registryId());
                    }
                }
                case HELD_ITEM -> {
                    if (!BuiltInRegistries.ITEM.containsKey(key.registryId())) {
                        throw new VocabularyFormatException("Unknown item registry id: " + key.registryId());
                    }
                }
            }
        }
    }
}
