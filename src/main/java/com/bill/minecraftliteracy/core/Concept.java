package com.bill.minecraftliteracy.core;

import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Optional;

public record Concept(
        String id,
        String word,
        List<String> spelling,
        Optional<Duration> cooldownOverride,
        Optional<Duration> displayOverride,
        Map<String, AudioClip> audio
) {
    public Concept(String id, String word, List<String> spelling, Optional<Duration> cooldownOverride,
                   Map<String, AudioClip> audio) {
        this(id, word, spelling, cooldownOverride, Optional.empty(), audio);
    }

    public Concept {
        if (id == null || id.isBlank()) {
            throw new IllegalArgumentException("Concept id must not be blank");
        }
        if (word == null || word.isBlank()) {
            throw new IllegalArgumentException("Concept word must not be blank");
        }
        spelling = List.copyOf(spelling);
        if (spelling.isEmpty()) {
            throw new IllegalArgumentException("Concept spelling must not be empty");
        }
        cooldownOverride = Objects.requireNonNull(cooldownOverride, "cooldownOverride");
        displayOverride = Objects.requireNonNull(displayOverride, "displayOverride");
        audio = Map.copyOf(audio);
    }

    public String spacedSpelling() {
        return String.join("  ", spelling);
    }
}

