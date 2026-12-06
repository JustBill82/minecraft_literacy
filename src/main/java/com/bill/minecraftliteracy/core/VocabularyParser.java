package com.bill.minecraftliteracy.core;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParseException;
import com.google.gson.JsonParser;
import net.minecraft.resources.Identifier;

import java.io.Reader;
import java.time.Duration;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.regex.Pattern;

public final class VocabularyParser {
    private static final Pattern CONCEPT_ID = Pattern.compile("[a-z0-9_]+");
    private static final Set<String> REQUIRED_AUDIO_CLIPS = Set.of("word", "spelling", "combined");

    private VocabularyParser() {
    }

    public static VocabularyCatalog parse(Reader reader) {
        try {
            JsonObject root = requireObject(JsonParser.parseReader(reader), "root");
            int schemaVersion = require(root, "schema_version").getAsInt();
            if (schemaVersion != 1) {
                throw new VocabularyFormatException("Unsupported schema_version: " + schemaVersion);
            }

            JsonArray conceptsJson = requireArray(root, "concepts");
            if (conceptsJson.isEmpty()) {
                throw new VocabularyFormatException("concepts must not be empty");
            }

            List<Concept> concepts = new ArrayList<>();
            Map<TriggerKey, Concept> triggerIndex = new LinkedHashMap<>();
            Set<String> conceptIds = new HashSet<>();
            Set<Identifier> soundEvents = new HashSet<>();

            for (JsonElement conceptElement : conceptsJson) {
                JsonObject conceptJson = requireObject(conceptElement, "concept");
                String id = requireString(conceptJson, "id");
                if (!CONCEPT_ID.matcher(id).matches()) {
                    throw new VocabularyFormatException("Invalid concept id: " + id);
                }
                if (!conceptIds.add(id)) {
                    throw new VocabularyFormatException("Duplicate concept id: " + id);
                }

                String word = requireString(conceptJson, "word");
                List<String> spelling = parseSpelling(conceptJson, id);
                if (!String.join("", spelling).equalsIgnoreCase(word.replace(" ", ""))) {
                    throw new VocabularyFormatException("Spelling does not match word for concept: " + id);
                }

                Optional<Duration> cooldownOverride = parseCooldown(conceptJson, id);
                Optional<Duration> displayOverride = parseDisplay(conceptJson, id);
                Map<String, AudioClip> audio = parseAudio(conceptJson, id, soundEvents);
                Concept concept = new Concept(id, word, spelling, cooldownOverride, displayOverride, audio);
                concepts.add(concept);

                // An empty list is allowed: such words are shown by the mod itself (the name card).
                JsonArray triggers = requireArray(conceptJson, "triggers");
                for (JsonElement triggerElement : triggers) {
                    JsonObject triggerJson = requireObject(triggerElement, "trigger for " + id);
                    TriggerType type = TriggerType.fromSerializedName(requireString(triggerJson, "type"));
                    JsonArray registryIds = requireArray(triggerJson, "registry_ids");
                    if (registryIds.isEmpty()) {
                        throw new VocabularyFormatException("Empty registry_ids for concept: " + id);
                    }
                    for (JsonElement registryElement : registryIds) {
                        String rawId = registryElement.getAsString();
                        Identifier registryId = parseNamespacedIdentifier(rawId, "registry id");
                        TriggerKey key = new TriggerKey(type, registryId);
                        Concept previous = triggerIndex.putIfAbsent(key, concept);
                        if (previous != null) {
                            throw new VocabularyFormatException(
                                    "Duplicate trigger mapping " + type.serializedName() + " / " + registryId
                            );
                        }
                    }
                }
            }

            return new VocabularyCatalog(concepts, triggerIndex);
        } catch (VocabularyFormatException exception) {
            throw exception;
        } catch (JsonParseException | IllegalStateException | NumberFormatException exception) {
            throw new VocabularyFormatException("Invalid vocabulary JSON", exception);
        }
    }

    private static List<String> parseSpelling(JsonObject conceptJson, String conceptId) {
        JsonArray spellingJson = requireArray(conceptJson, "spelling");
        if (spellingJson.isEmpty()) {
            throw new VocabularyFormatException("Empty spelling for concept: " + conceptId);
        }
        List<String> spelling = new ArrayList<>();
        for (JsonElement letterElement : spellingJson) {
            String letter = letterElement.getAsString();
            if (letter.isBlank()) {
                throw new VocabularyFormatException("Blank spelling element for concept: " + conceptId);
            }
            spelling.add(letter);
        }
        return spelling;
    }

    private static Optional<Duration> parseCooldown(JsonObject conceptJson, String conceptId) {
        JsonElement value = conceptJson.get("cooldown_seconds");
        if (value == null || value.isJsonNull()) {
            return Optional.empty();
        }
        double seconds = value.getAsDouble();
        if (!Double.isFinite(seconds) || seconds < 0) {
            throw new VocabularyFormatException("Invalid cooldown_seconds for concept: " + conceptId);
        }
        return Optional.of(Duration.ofMillis(Math.round(seconds * 1_000.0)));
    }

    private static Optional<Duration> parseDisplay(JsonObject conceptJson, String conceptId) {
        JsonElement value = conceptJson.get("display_seconds");
        if (value == null || value.isJsonNull()) {
            return Optional.empty();
        }
        double seconds = value.getAsDouble();
        if (!Double.isFinite(seconds) || seconds < 8 || seconds > 30) {
            throw new VocabularyFormatException("Invalid display_seconds for concept: " + conceptId);
        }
        return Optional.of(Duration.ofMillis(Math.round(seconds * 1_000.0)));
    }

    private static Map<String, AudioClip> parseAudio(
            JsonObject conceptJson,
            String conceptId,
            Set<Identifier> soundEvents
    ) {
        JsonObject audioJson = requireObject(require(conceptJson, "audio"), "audio for " + conceptId);
        for (String requiredClip : REQUIRED_AUDIO_CLIPS) {
            if (!audioJson.has(requiredClip)) {
                throw new VocabularyFormatException("Missing audio clip " + requiredClip + " for concept: " + conceptId);
            }
        }

        Map<String, AudioClip> audio = new LinkedHashMap<>();
        for (Map.Entry<String, JsonElement> entry : audioJson.entrySet()) {
            String clipType = entry.getKey();
            if (!REQUIRED_AUDIO_CLIPS.contains(clipType) && !clipType.equals("phonics")) {
                throw new VocabularyFormatException("Unsupported audio clip type: " + clipType);
            }
            JsonObject clipJson = requireObject(entry.getValue(), clipType + " clip for " + conceptId);
            String text = requireString(clipJson, "text");
            Identifier event = parseNamespacedIdentifier(requireString(clipJson, "event"), "sound event");
            if (!soundEvents.add(event)) {
                throw new VocabularyFormatException("Duplicate sound event: " + event);
            }
            audio.put(clipType, new AudioClip(text, event));
        }
        return audio;
    }

    private static Identifier parseNamespacedIdentifier(String rawId, String description) {
        if (rawId.indexOf(':') <= 0) {
            throw new VocabularyFormatException("Expected namespaced " + description + ": " + rawId);
        }
        Identifier identifier = Identifier.tryParse(rawId);
        if (identifier == null) {
            throw new VocabularyFormatException("Invalid " + description + ": " + rawId);
        }
        return identifier;
    }

    private static JsonElement require(JsonObject object, String member) {
        JsonElement element = object.get(member);
        if (element == null || element.isJsonNull()) {
            throw new VocabularyFormatException("Missing required member: " + member);
        }
        return element;
    }

    private static String requireString(JsonObject object, String member) {
        String value = require(object, member).getAsString();
        if (value.isBlank()) {
            throw new VocabularyFormatException("Blank required member: " + member);
        }
        return value;
    }

    private static JsonArray requireArray(JsonObject object, String member) {
        JsonElement element = require(object, member);
        if (!element.isJsonArray()) {
            throw new VocabularyFormatException("Expected array: " + member);
        }
        return element.getAsJsonArray();
    }

    private static JsonObject requireObject(JsonElement element, String description) {
        if (element == null || !element.isJsonObject()) {
            throw new VocabularyFormatException("Expected object: " + description);
        }
        return element.getAsJsonObject();
    }
}

