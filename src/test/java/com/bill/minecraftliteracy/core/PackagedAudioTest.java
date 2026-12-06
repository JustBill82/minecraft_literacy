package com.bill.minecraftliteracy.core;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import org.junit.jupiter.api.Test;

import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

final class PackagedAudioTest {
    @Test
    void soundsJsonListsEveryCanonicalClipInSortedOrder() throws IOException {
        JsonObject vocabulary = readJson("/assets/literacy/vocabulary.json");
        JsonObject sounds = readJson("/assets/literacy/sounds.json");
        List<String> expected = new java.util.ArrayList<>();
        vocabulary.getAsJsonArray("concepts").forEach(element -> {
            String id = element.getAsJsonObject().get("id").getAsString();
            expected.add("combined." + id);
            expected.add("spelling." + id);
            expected.add("word." + id);
        });
        for (char letter = 'a'; letter <= 'z'; letter++) {
            expected.add("letter." + letter);
        }
        expected.sort(String::compareTo);
        assertEquals(expected, sounds.keySet().stream().toList());
    }

    @Test
    void combinedOggClipsArePackaged() throws IOException {
        JsonObject vocabulary = readJson("/assets/literacy/vocabulary.json");
        vocabulary.getAsJsonArray("concepts").forEach(element -> {
            String conceptId = element.getAsJsonObject().get("id").getAsString();
            for (String folder : List.of("words", "spellings", "combined")) {
                assertNotNull(
                        getClass().getResource("/assets/literacy/sounds/" + folder + "/" + conceptId + ".ogg"),
                        () -> "Missing " + folder + "/" + conceptId + ".ogg"
                );
            }
        });
    }

    @Test
    void letterClipsAndTimingsArePackagedForEveryWord() throws IOException {
        for (char letter = 'a'; letter <= 'z'; letter++) {
            assertNotNull(getClass().getResource("/assets/literacy/sounds/letters/" + letter + ".ogg"));
        }
        JsonObject vocabulary = readJson("/assets/literacy/vocabulary.json");
        JsonObject timings = readJson("/assets/literacy/timings.json");
        vocabulary.getAsJsonArray("concepts").forEach(element -> {
            JsonObject concept = element.getAsJsonObject();
            String id = concept.get("id").getAsString();
            assertTrue(timings.has(id), "Missing timings for " + id);
            assertEquals(concept.getAsJsonArray("spelling").size(),
                    timings.getAsJsonObject(id).getAsJsonArray("letters_ms").size(), id);
        });
    }

    @Test
    void pythonAndKokoroStayOutOfClientResources() {
        assertTrue(getClass().getResource("/tools/literacy_content.py") == null);
        assertTrue(getClass().getResource("/pyproject.toml") == null);
        assertTrue(getClass().getResource("/content_staging/staging_content.py") == null);
    }

    private JsonObject readJson(String resource) throws IOException {
        try (InputStream stream = getClass().getResourceAsStream(resource)) {
            assertNotNull(stream, "Missing " + resource);
            return JsonParser.parseReader(new InputStreamReader(stream, StandardCharsets.UTF_8)).getAsJsonObject();
        }
    }
}
