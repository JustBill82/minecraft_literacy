package com.bill.minecraftliteracy.core;

import org.junit.jupiter.api.Test;

import java.io.StringReader;
import java.time.Duration;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;

final class LiteracyConfigTest {
    @Test
    void gameplayLoggingCanBeDisabledAndRoundTrips() {
        assertTrue(LiteracyConfig.DEFAULT.actionLoggingEnabled());
        LiteracyConfig disabled = LiteracyConfig.parse(new StringReader("{\"action_logging_enabled\":false}"));
        assertFalse(disabled.actionLoggingEnabled());
        assertEquals(disabled, LiteracyConfig.parse(new StringReader(disabled.toJson().toString())));
        assertThrows(IllegalArgumentException.class, () -> LiteracyConfig.parse(
                new StringReader("{\"action_logging_enabled\":\"false\"}")));
    }
    @Test
    void usesDefaultsForMissingMembers() {
        LiteracyConfig config = LiteracyConfig.parse(new StringReader("{}"));

        assertEquals(LiteracyConfig.DEFAULT, config);
        assertEquals(LiteracyConfig.AudioMode.COMBINED, config.audioMode());
    }

    @Test
    void parsesFractionalDurations() {
        LiteracyConfig config = LiteracyConfig.parse(new StringReader("""
                {
                  "display_duration_seconds": 8.75,
                  "concept_cooldown_seconds": 12.5
                }
                """));

        assertEquals(Duration.ofMillis(8_750), config.displayDuration());
        assertEquals(Duration.ofMillis(12_500), config.conceptCooldown());
        assertEquals(LiteracyConfig.DEFAULT_AUDIO_VOLUME, config.audioVolume());
        assertEquals(LiteracyConfig.AudioMode.COMBINED, config.audioMode());
    }

    @Test
    void acceptsDisplayDurationBounds() {
        assertEquals(
                Duration.ofSeconds(8),
                LiteracyConfig.parse(new StringReader("{\"display_duration_seconds\": 8}")).displayDuration()
        );
        assertEquals(
                Duration.ofSeconds(30),
                LiteracyConfig.parse(new StringReader("{\"display_duration_seconds\": 30}")).displayDuration()
        );
    }

    @Test
    void parsesAudioVolume() {
        LiteracyConfig config = LiteracyConfig.parse(new StringReader("""
                {
                  "audio_volume": 0.5
                }
                """));

        assertEquals(0.5F, config.audioVolume());
    }

    @Test
    void parsesAndRoundTripsWordAudioMode() {
        LiteracyConfig config = LiteracyConfig.parse(new StringReader("""
                {
                  "audio_mode": "word"
                }
                """));

        assertEquals(LiteracyConfig.AudioMode.WORD, config.audioMode());
        assertEquals("word", config.toJson().get("audio_mode").getAsString());
        assertEquals(config, LiteracyConfig.parse(new StringReader(config.toJson().toString())));
    }

    @Test
    void rejectsUnknownAudioMode() {
        assertThrows(
                IllegalArgumentException.class,
                () -> LiteracyConfig.parse(new StringReader("{\"audio_mode\":\"spelling\"}"))
        );
    }

    @Test
    void rejectsUnsafeDurations() {
        assertThrows(
                IllegalArgumentException.class,
                () -> LiteracyConfig.parse(new StringReader("{\"display_duration_seconds\": 0}"))
        );
        assertThrows(
                IllegalArgumentException.class,
                () -> LiteracyConfig.parse(new StringReader("{\"display_duration_seconds\": 5}"))
        );
        assertThrows(
                IllegalArgumentException.class,
                () -> LiteracyConfig.parse(new StringReader("{\"concept_cooldown_seconds\": -1}"))
        );
        assertThrows(
                IllegalArgumentException.class,
                () -> LiteracyConfig.parse(new StringReader("{\"display_duration_seconds\": 31}"))
        );
        assertThrows(
                IllegalArgumentException.class,
                () -> LiteracyConfig.parse(new StringReader("{\"audio_volume\": 1.1}"))
        );
        assertThrows(
                IllegalArgumentException.class,
                () -> LiteracyConfig.parse(new StringReader("{\"audio_volume\": -0.1}"))
        );
    }
}
