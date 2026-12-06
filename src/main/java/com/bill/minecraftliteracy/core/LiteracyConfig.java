package com.bill.minecraftliteracy.core;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;

import java.io.Reader;
import java.time.Duration;
import java.util.Objects;

public record LiteracyConfig(
        Duration displayDuration,
        Duration conceptCooldown,
        float audioVolume,
        AudioMode audioMode,
        boolean actionLoggingEnabled,
        Features features
) {
    /**
     * Parent switches for each teaching feature. Keys are plain words so the config
     * file reads like settings, not research.
     */
    public record Features(
            boolean typingLetters,
            boolean inventoryWords,
            boolean letterGlow,
            int spellUpToLetters,
            boolean growingGaps,
            String nameCard
    ) {
        public static final Features DEFAULT = new Features(true, true, true, 8, true, "");

        public Features {
            if (spellUpToLetters < 0 || spellUpToLetters > 40) {
                throw new IllegalArgumentException("spell_up_to_letters must be between 0 and 40");
            }
            nameCard = nameCard == null ? "" : nameCard.trim();
        }

        static Features parse(JsonObject root) {
            return new Features(
                    flag(root, "typing_letters", DEFAULT.typingLetters),
                    flag(root, "inventory_words", DEFAULT.inventoryWords),
                    flag(root, "letter_glow", DEFAULT.letterGlow),
                    root.has("spell_up_to_letters") ? root.get("spell_up_to_letters").getAsInt() : DEFAULT.spellUpToLetters,
                    flag(root, "growing_gaps", DEFAULT.growingGaps),
                    root.has("name_card") ? root.get("name_card").getAsString() : DEFAULT.nameCard
            );
        }

        void write(JsonObject root) {
            root.addProperty("typing_letters", typingLetters);
            root.addProperty("inventory_words", inventoryWords);
            root.addProperty("letter_glow", letterGlow);
            root.addProperty("spell_up_to_letters", spellUpToLetters);
            root.addProperty("growing_gaps", growingGaps);
            root.addProperty("name_card", nameCard);
        }

        private static boolean flag(JsonObject root, String key, boolean fallback) {
            return root.has(key) ? requireBoolean(root, key) : fallback;
        }
    }

    public enum AudioMode {
        COMBINED("combined"),
        WORD("word");

        private final String value;

        AudioMode(String value) {
            this.value = value;
        }

        public String value() {
            return value;
        }

        public static AudioMode parse(String value) {
            String normalized = Objects.requireNonNull(value, "audio mode");
            for (AudioMode mode : values()) {
                if (mode.value.equals(normalized)) {
                    return mode;
                }
            }
            throw new IllegalArgumentException("audio mode must be one of: combined, word");
        }
    }

    private static final Duration MIN_DISPLAY_DURATION = Duration.ofSeconds(8);
    private static final Duration MAX_DISPLAY_DURATION = Duration.ofSeconds(30);
    private static final Duration MAX_CONCEPT_COOLDOWN = Duration.ofDays(1);
    public static final float DEFAULT_AUDIO_VOLUME = 0.75F;
    public static final LiteracyConfig DEFAULT = new LiteracyConfig(
            MIN_DISPLAY_DURATION,
            Duration.ofSeconds(60),
            DEFAULT_AUDIO_VOLUME,
            AudioMode.COMBINED
    );

    public LiteracyConfig(Duration displayDuration, Duration conceptCooldown, float audioVolume, AudioMode audioMode) {
        this(displayDuration, conceptCooldown, audioVolume, audioMode, true);
    }

    public LiteracyConfig(Duration displayDuration, Duration conceptCooldown, float audioVolume, AudioMode audioMode,
                          boolean actionLoggingEnabled) {
        this(displayDuration, conceptCooldown, audioVolume, audioMode, actionLoggingEnabled, Features.DEFAULT);
    }

    public LiteracyConfig withFeatures(Features next) {
        return new LiteracyConfig(displayDuration, conceptCooldown, audioVolume, audioMode, actionLoggingEnabled, next);
    }

    public LiteracyConfig(Duration displayDuration, Duration conceptCooldown) {
        this(displayDuration, conceptCooldown, DEFAULT_AUDIO_VOLUME, AudioMode.COMBINED);
    }

    public LiteracyConfig(Duration displayDuration, Duration conceptCooldown, float audioVolume) {
        this(displayDuration, conceptCooldown, audioVolume, AudioMode.COMBINED);
    }

    public LiteracyConfig {
        Objects.requireNonNull(displayDuration, "display duration");
        Objects.requireNonNull(conceptCooldown, "concept cooldown");
        Objects.requireNonNull(audioMode, "audio mode");
        Objects.requireNonNull(features, "features");
        if (displayDuration.compareTo(MIN_DISPLAY_DURATION) < 0 || displayDuration.compareTo(MAX_DISPLAY_DURATION) > 0) {
            throw new IllegalArgumentException("display duration must be at least 8 and at most 30 seconds");
        }
        if (conceptCooldown.isNegative() || conceptCooldown.compareTo(MAX_CONCEPT_COOLDOWN) > 0) {
            throw new IllegalArgumentException("concept cooldown must be between 0 and 86400 seconds");
        }
        if (!Float.isFinite(audioVolume) || audioVolume < 0.0F || audioVolume > 1.0F) {
            throw new IllegalArgumentException("audio volume must be between 0 and 1");
        }
    }

    public static LiteracyConfig parse(Reader reader) {
        JsonObject root = JsonParser.parseReader(reader).getAsJsonObject();
        double displaySeconds = root.has("display_duration_seconds")
                ? root.get("display_duration_seconds").getAsDouble()
                : DEFAULT.displayDuration.toMillis() / 1_000.0;
        double cooldownSeconds = root.has("concept_cooldown_seconds")
                ? root.get("concept_cooldown_seconds").getAsDouble()
                : DEFAULT.conceptCooldown.toMillis() / 1_000.0;
        float volume = root.has("audio_volume")
                ? root.get("audio_volume").getAsFloat()
                : DEFAULT_AUDIO_VOLUME;
        AudioMode audioMode = root.has("audio_mode")
                ? AudioMode.parse(root.get("audio_mode").getAsString())
                : AudioMode.COMBINED;
        if (!Double.isFinite(displaySeconds) || !Double.isFinite(cooldownSeconds) || !Float.isFinite(volume)) {
            throw new IllegalArgumentException("config values must be finite numbers");
        }
        return new LiteracyConfig(
                Duration.ofMillis(Math.round(displaySeconds * 1_000.0)),
                Duration.ofMillis(Math.round(cooldownSeconds * 1_000.0)),
                volume,
                audioMode,
                root.has("action_logging_enabled")
                        ? requireBoolean(root, "action_logging_enabled") : true,
                Features.parse(root)
        );
    }

    private static boolean requireBoolean(JsonObject root, String key) {
        if (!root.get(key).isJsonPrimitive() || !root.getAsJsonPrimitive(key).isBoolean()) {
            throw new IllegalArgumentException(key + " must be a boolean");
        }
        return root.get(key).getAsBoolean();
    }

    public JsonObject toJson() {
        JsonObject root = new JsonObject();
        root.addProperty("display_duration_seconds", displayDuration.toMillis() / 1_000.0);
        root.addProperty("concept_cooldown_seconds", conceptCooldown.toMillis() / 1_000.0);
        root.addProperty("audio_volume", audioVolume);
        root.addProperty("audio_mode", audioMode.value());
        root.addProperty("action_logging_enabled", actionLoggingEnabled);
        features.write(root);
        return root;
    }
}
