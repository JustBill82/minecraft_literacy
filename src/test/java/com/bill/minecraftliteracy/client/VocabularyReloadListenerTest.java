package com.bill.minecraftliteracy.client;

import com.bill.minecraftliteracy.core.VocabularyFormatException;
import com.bill.minecraftliteracy.core.VocabularyParser;
import net.minecraft.SharedConstants;
import net.minecraft.server.Bootstrap;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;

import java.io.StringReader;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

final class VocabularyReloadListenerTest {
    @BeforeAll
    static void bootstrapMinecraft() {
        SharedConstants.tryDetectVersion();
        Bootstrap.bootStrap();
    }

    @Test
    void acceptsRegisteredEntityTypes() {
        assertDoesNotThrow(() -> VocabularyReloadListener.validateRegistryIds(
                VocabularyParser.parse(new StringReader(vocabulary("attack_entity", "minecraft:zombie")))
        ));
    }

    @Test
    void rejectsUnknownEntityTypes() {
        VocabularyFormatException exception = assertThrows(
                VocabularyFormatException.class,
                () -> VocabularyReloadListener.validateRegistryIds(
                        VocabularyParser.parse(new StringReader(vocabulary("attack_entity", "minecraft:not_an_entity")))
                )
        );

        assertEquals("Unknown entity registry id: minecraft:not_an_entity", exception.getMessage());
    }

    @Test
    void acceptsRegisteredBlockInteractionTypes() {
        for (String triggerType : new String[] {"attack_block", "place_block"}) {
            assertDoesNotThrow(() -> VocabularyReloadListener.validateRegistryIds(
                    VocabularyParser.parse(new StringReader(vocabulary(triggerType, "minecraft:stone")))
            ));
        }
    }

    @Test
    void rejectsUnknownBlockInteractionTypes() {
        VocabularyFormatException exception = assertThrows(
                VocabularyFormatException.class,
                () -> VocabularyReloadListener.validateRegistryIds(
                        VocabularyParser.parse(new StringReader(vocabulary("place_block", "minecraft:not_a_block")))
                )
        );

        assertEquals("Unknown block registry id: minecraft:not_a_block", exception.getMessage());
    }

    @Test
    void acceptsRegisteredEntityInteractionTypes() {
        for (String triggerType : new String[] {"attack_entity", "spawn_entity", "use_entity"}) {
            assertDoesNotThrow(() -> VocabularyReloadListener.validateRegistryIds(
                    VocabularyParser.parse(new StringReader(vocabulary(triggerType, "minecraft:zombie")))
            ));
        }
    }

    @Test
    void acceptsRegisteredItems() {
        assertDoesNotThrow(() -> VocabularyReloadListener.validateRegistryIds(
                VocabularyParser.parse(new StringReader(vocabulary("held_item", "minecraft:iron_sword")))
        ));
    }

    @Test
    void rejectsUnknownItems() {
        VocabularyFormatException exception = assertThrows(
                VocabularyFormatException.class,
                () -> VocabularyReloadListener.validateRegistryIds(
                        VocabularyParser.parse(new StringReader(vocabulary("held_item", "minecraft:not_an_item")))
                )
        );

        assertEquals("Unknown item registry id: minecraft:not_an_item", exception.getMessage());
    }

    private static String vocabulary(String triggerType, String registryId) {
        return """
                {
                  "schema_version": 1,
                  "concepts": [{
                    "id": "zombie",
                    "word": "ZOMBIE",
                    "spelling": ["Z", "O", "M", "B", "I", "E"],
                    "triggers": [{
                      "type": "%s",
                      "registry_ids": ["%s"]
                    }],
                    "audio": {
                      "word": {"text": "Zombie.", "event": "literacy:word.zombie"},
                      "spelling": {"text": "Z, O, M, B, I, E.", "event": "literacy:spelling.zombie"},
                      "combined": {"text": "Zombie. Z, O, M, B, I, E.", "event": "literacy:combined.zombie"}
                    }
                  }]
                }
                """.formatted(triggerType, registryId);
    }
}
