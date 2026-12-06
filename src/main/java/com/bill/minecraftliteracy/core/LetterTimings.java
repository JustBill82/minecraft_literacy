package com.bill.minecraftliteracy.core;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;

import java.io.Reader;
import java.util.HashMap;
import java.util.Map;

/** When each letter is spoken inside a word's combined clip (generated as timings.json). */
public final class LetterTimings {
    private static final LetterTimings EMPTY = new LetterTimings(Map.of());

    private final Map<String, int[]> startsByConcept;

    private LetterTimings(Map<String, int[]> startsByConcept) {
        this.startsByConcept = Map.copyOf(startsByConcept);
    }

    public static LetterTimings empty() {
        return EMPTY;
    }

    public static LetterTimings parse(Reader reader) {
        JsonObject root = JsonParser.parseReader(reader).getAsJsonObject();
        Map<String, int[]> starts = new HashMap<>();
        for (Map.Entry<String, JsonElement> entry : root.entrySet()) {
            JsonObject timing = entry.getValue().getAsJsonObject();
            var array = timing.getAsJsonArray("letters_ms");
            // The last slot holds when the final letter ends.
            int[] values = new int[array.size() + 1];
            for (int i = 0; i < array.size(); i++) {
                values[i] = array.get(i).getAsInt();
            }
            values[array.size()] = timing.get("end_ms").getAsInt();
            starts.put(entry.getKey(), values);
        }
        return new LetterTimings(starts);
    }

    /**
     * How many letters have started being spoken at {@code elapsedMillis}: 0 while the word is
     * still playing, up to the letter count while spelling, letter count + 1 once the last letter
     * has finished, or -1 without timings for this word.
     */
    public int lettersStarted(String conceptId, long elapsedMillis) {
        int[] marks = startsByConcept.get(conceptId);
        if (marks == null) {
            return -1;
        }
        int started = 0;
        while (started < marks.length && marks[started] <= elapsedMillis) {
            started++;
        }
        return started;
    }
}
