package com.bill.minecraftliteracy.core;

import net.minecraft.SharedConstants;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.server.Bootstrap;
import net.minecraft.resources.Identifier;
import org.junit.jupiter.api.Test;

import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.Reader;
import java.nio.charset.StandardCharsets;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

final class CanonicalVocabularyTest {
    @Test
    void packagedVocabularyParsesAndNamesRealBlocks() throws IOException {
        SharedConstants.tryDetectVersion();
        Bootstrap.bootStrap();
        InputStream resource = getClass().getResourceAsStream("/assets/literacy/vocabulary.json");
        assertNotNull(resource);
        try (Reader reader = new InputStreamReader(resource, StandardCharsets.UTF_8)) {
            VocabularyCatalog catalog = VocabularyParser.parse(reader);

            assertTrue(catalog.concepts().size() >= 3);
            assertFalse(catalog.triggerKeys().isEmpty());
            assertTrue(catalog.triggerKeys().stream().allMatch(key -> switch (key.type()) {
                case ATTACK_BLOCK, PLACE_BLOCK -> BuiltInRegistries.BLOCK.containsKey(key.registryId());
                case ATTACK_ENTITY, SPAWN_ENTITY, USE_ENTITY -> BuiltInRegistries.ENTITY_TYPE.containsKey(key.registryId());
                case HELD_ITEM -> BuiltInRegistries.ITEM.containsKey(key.registryId());
            }));
        }
    }

    @Test
    void interactionMappingsKeepConceptIdentity() throws IOException {
        SharedConstants.tryDetectVersion();
        Bootstrap.bootStrap();
        try (Reader reader = new InputStreamReader(
                getClass().getResourceAsStream("/assets/literacy/vocabulary.json"),
                StandardCharsets.UTF_8
        )) {
            VocabularyCatalog catalog = VocabularyParser.parse(reader);
            for (var key : catalog.triggerKeys()) {
                switch (key.type()) {
                    case ATTACK_BLOCK -> assertSameConcept(catalog, key, TriggerType.PLACE_BLOCK);
                    case ATTACK_ENTITY -> {
                        assertSameConcept(catalog, key, TriggerType.SPAWN_ENTITY);
                        assertSameConcept(catalog, key, TriggerType.USE_ENTITY);
                    }
                    case PLACE_BLOCK, SPAWN_ENTITY, USE_ENTITY, HELD_ITEM -> { }
                }
            }
        }
    }

    private static void assertSameConcept(VocabularyCatalog catalog, TriggerKey source, TriggerType matchingType) {
        assertEquals(
                catalog.lookup(source.type(), source.registryId()).orElseThrow().id(),
                catalog.lookup(matchingType, source.registryId()).orElseThrow().id()
        );
    }

    @Test
    void creativeHotbarNamesBlocksAndSpawnEggsWithExistingConcepts() throws IOException {
        SharedConstants.tryDetectVersion();
        Bootstrap.bootStrap();
        try (Reader reader = new InputStreamReader(
                getClass().getResourceAsStream("/assets/literacy/vocabulary.json"), StandardCharsets.UTF_8)) {
            VocabularyCatalog catalog = VocabularyParser.parse(reader);
            assertEquals("llama", catalog.lookup(TriggerType.HELD_ITEM, Identifier.parse("minecraft:llama_spawn_egg")).orElseThrow().id());
            assertEquals("cow", catalog.lookup(TriggerType.HELD_ITEM, Identifier.parse("minecraft:cow_spawn_egg")).orElseThrow().id());
            assertEquals("fence", catalog.lookup(TriggerType.HELD_ITEM, Identifier.parse("minecraft:oak_fence")).orElseThrow().id());
            assertEquals("rock", catalog.lookup(TriggerType.HELD_ITEM, Identifier.parse("minecraft:stone")).orElseThrow().id());
            assertEquals("seed", catalog.lookup(TriggerType.HELD_ITEM, Identifier.parse("minecraft:wheat_seeds")).orElseThrow().id());
            assertEquals("bucket", catalog.lookup(TriggerType.HELD_ITEM, Identifier.parse("minecraft:powder_snow_bucket")).orElseThrow().id());
        }
    }

    @Test
    void frequentMobVariantsAndFishBucketsReuseHonestExistingConcepts() throws IOException {
        SharedConstants.tryDetectVersion();
        Bootstrap.bootStrap();
        try (Reader reader = new InputStreamReader(
                getClass().getResourceAsStream("/assets/literacy/vocabulary.json"), StandardCharsets.UTF_8)) {
            VocabularyCatalog catalog = VocabularyParser.parse(reader);

            for (String entity : new String[] {"bogged", "parched", "stray", "wither_skeleton"}) {
                assertEntityFamily(catalog, entity, "skeleton");
            }
            for (String entity : new String[] {"drowned", "husk"}) {
                assertEntityFamily(catalog, entity, "zombie");
            }
            assertEntityFamily(catalog, "glow_squid", "squid");

            assertHeldItem(catalog, "cod_bucket", "cod");
            assertHeldItem(catalog, "salmon_bucket", "fish");
            assertHeldItem(catalog, "tropical_fish_bucket", "fish");
            assertHeldItem(catalog, "pufferfish_bucket", "pufferfish");
            assertHeldItem(catalog, "axolotl_bucket", "axolotl");
            assertHeldItem(catalog, "tadpole_bucket", "tadpole");
        }
    }

    private static void assertEntityFamily(VocabularyCatalog catalog, String registryPath, String conceptId) {
        Identifier entityId = Identifier.fromNamespaceAndPath("minecraft", registryPath);
        assertEquals(conceptId, catalog.lookup(TriggerType.ATTACK_ENTITY, entityId).orElseThrow().id());
        assertEquals(conceptId, catalog.lookup(TriggerType.SPAWN_ENTITY, entityId).orElseThrow().id());
        assertEquals(conceptId, catalog.lookup(TriggerType.USE_ENTITY, entityId).orElseThrow().id());
        assertHeldItem(catalog, registryPath + "_spawn_egg", conceptId);
    }

    private static void assertHeldItem(VocabularyCatalog catalog, String registryPath, String conceptId) {
        Identifier itemId = Identifier.fromNamespaceAndPath("minecraft", registryPath);
        assertEquals(conceptId, catalog.lookup(TriggerType.HELD_ITEM, itemId).orElseThrow().id());
    }
}
