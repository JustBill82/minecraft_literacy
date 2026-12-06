package com.bill.minecraftliteracy.core;

import net.minecraft.resources.Identifier;
import org.junit.jupiter.api.Test;

import java.io.StringReader;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

final class VocabularyParserTest {
    @Test
    void parsesAndIndexesAValidConcept() {
        VocabularyCatalog catalog = VocabularyParser.parse(new StringReader(vocabulary(concept(
                "rock",
                "ROCK",
                "[\"R\", \"O\", \"C\", \"K\"]",
                "minecraft:stone"
        ))));

        assertEquals(1, catalog.concepts().size());
        assertEquals(
                "rock",
                catalog.lookup(TriggerType.ATTACK_BLOCK, Identifier.parse("minecraft:stone"))
                        .orElseThrow()
                        .id()
        );
        assertEquals(
                "R  O  C  K",
                catalog.concepts().getFirst().spacedSpelling()
        );
    }

    @Test
    void parsesAndIndexesAHeldItemConcept() {
        String json = vocabulary(concept(
                "sword",
                "SWORD",
                "[\"S\", \"W\", \"O\", \"R\", \"D\"]",
                "minecraft:iron_sword"
        ).replace("attack_block", "held_item"));

        VocabularyCatalog catalog = VocabularyParser.parse(new StringReader(json));

        assertEquals(
                "sword",
                catalog.lookup(TriggerType.HELD_ITEM, Identifier.parse("minecraft:iron_sword"))
                        .orElseThrow()
                        .id()
        );
        assertTrue(catalog.lookup(
                TriggerType.HELD_ITEM,
                Identifier.parse("minecraft:iron_axe")
        ).isEmpty());
    }

    @Test
    void parsesNewInteractionTriggerTypes() {
        for (String triggerType : new String[] {"place_block", "spawn_entity", "use_entity"}) {
            VocabularyCatalog catalog = VocabularyParser.parse(new StringReader(
                    vocabulary(concept("rock", "ROCK", "[\"R\", \"O\", \"C\", \"K\"]", "minecraft:stone")
                            .replace("attack_block", triggerType))
            ));

            assertEquals(
                    "rock",
                    catalog.lookup(TriggerType.fromSerializedName(triggerType), Identifier.parse("minecraft:stone"))
                            .orElseThrow()
                            .id()
            );
        }
    }

    @Test
    void rejectsDuplicateTriggerMappings() {
        String concepts = concept("rock", "ROCK", "[\"R\", \"O\", \"C\", \"K\"]", "minecraft:stone")
                + ","
                + concept("stone", "STONE", "[\"S\", \"T\", \"O\", \"N\", \"E\"]", "minecraft:stone");

        VocabularyFormatException exception = assertThrows(
                VocabularyFormatException.class,
                () -> VocabularyParser.parse(new StringReader(vocabulary(concepts)))
        );
        assertEquals(
                "Duplicate trigger mapping attack_block / minecraft:stone",
                exception.getMessage()
        );
    }

    @Test
    void rejectsSpellingThatDoesNotMatchTheWord() {
        String json = vocabulary(concept(
                "rock",
                "ROCK",
                "[\"R\", \"O\", \"C\"]",
                "minecraft:stone"
        ));

        VocabularyFormatException exception = assertThrows(
                VocabularyFormatException.class,
                () -> VocabularyParser.parse(new StringReader(json))
        );
        assertEquals("Spelling does not match word for concept: rock", exception.getMessage());
    }

    @Test
    void rejectsUnknownTriggerTypes() {
        String json = vocabulary(concept(
                "rock",
                "ROCK",
                "[\"R\", \"O\", \"C\", \"K\"]",
                "minecraft:stone"
        ).replace("attack_block", "look_at_block"));

        assertThrows(
                VocabularyFormatException.class,
                () -> VocabularyParser.parse(new StringReader(json))
        );
    }

    @Test
    void parsesAnOptionalDisplayOverrideAndRejectsOutOfRangeValues() {
        String rock = concept("rock", "ROCK", "[\"R\", \"O\", \"C\", \"K\"]", "minecraft:stone");
        VocabularyCatalog catalog = VocabularyParser.parse(new StringReader(vocabulary(
                rock.replaceFirst("\"word\": \"ROCK\",", "\"word\": \"ROCK\", \"display_seconds\": 10.0,")
        )));
        assertEquals(java.time.Duration.ofSeconds(10), catalog.concepts().getFirst().displayOverride().orElseThrow());
        assertTrue(VocabularyParser.parse(new StringReader(vocabulary(rock))).concepts().getFirst()
                .displayOverride().isEmpty());
        assertThrows(VocabularyFormatException.class, () -> VocabularyParser.parse(new StringReader(vocabulary(
                rock.replaceFirst("\"word\": \"ROCK\",", "\"word\": \"ROCK\", \"display_seconds\": 5,")
        ))));
    }

    private static String vocabulary(String concepts) {
        return """
                {
                  "schema_version": 1,
                  "concepts": [%s]
                }
                """.formatted(concepts);
    }

    private static String concept(String id, String word, String spelling, String blockId) {
        return """
                {
                  "id": "%s",
                  "word": "%s",
                  "spelling": %s,
                  "triggers": [{
                    "type": "attack_block",
                    "registry_ids": ["%s"]
                  }],
                  "audio": {
                    "word": {"text": "%s.", "event": "literacy:word.%s"},
                    "spelling": {"text": "%s.", "event": "literacy:spelling.%s"},
                    "combined": {"text": "%s. %s.", "event": "literacy:combined.%s"}
                  }
                }
                """.formatted(
                id,
                word,
                spelling,
                blockId,
                word,
                id,
                word,
                id,
                word,
                word,
                id
        );
    }
}
