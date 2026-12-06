package com.bill.minecraftliteracy.core;

import java.time.Duration;
import java.util.HashMap;
import java.util.Map;
import java.util.Optional;
import java.util.function.BiConsumer;
import java.util.function.LongSupplier;

public final class ExposureManager {
    private static final long FADE_DURATION_MILLIS = 250;
    /** Growing gaps: the first repeat may come after 30 s, then 1, 2, 4, 8 minutes, capped at 10. */
    static final long FIRST_GAP_MILLIS = 30_000;
    static final long MAX_GAP_MILLIS = 600_000;

    private final LiteracyConfig config;
    private final LongSupplier clockMillis;
    private final Map<String, Long> lastShownByConcept = new HashMap<>();
    private final Map<String, Integer> timesShownByConcept = new HashMap<>();
    private ActiveExposure activeExposure;
    private final BiConsumer<Concept, String> observer;

    public ExposureManager(LiteracyConfig config, LongSupplier clockMillis) {
        this(config, clockMillis, (concept, outcome) -> { });
    }

    public ExposureManager(LiteracyConfig config, LongSupplier clockMillis, BiConsumer<Concept, String> observer) {
        this.config = config;
        this.clockMillis = clockMillis;
        this.observer = observer;
    }

    public boolean tryExpose(Concept concept) {
        return tryExpose(concept, false);
    }

    /** Shows the card if allowed. {@code wordOnly} asks for the spoken word without letters. */
    public boolean tryExpose(Concept concept, boolean wordOnly) {
        long now = clockMillis.getAsLong();
        clearExpired(now);
        if (activeExposure != null) {
            observer.accept(concept, "active_card");
            return false;
        }

        Long lastShown = lastShownByConcept.get(concept.id());
        if (lastShown != null && now - lastShown < gapBeforeRepeat(concept).toMillis()) {
            observer.accept(concept, "cooldown");
            return false;
        }

        // A clip longer than the configured card keeps its card up until it finishes.
        Duration display = concept.displayOverride()
                .filter(override -> override.compareTo(config.displayDuration()) > 0)
                .orElse(config.displayDuration());
        SpeechPlan plan = SpeechPlan.choose(concept, config, wordOnly);
        activeExposure = new ActiveExposure(concept, now, now + display.toMillis(), plan);
        lastShownByConcept.put(concept.id(), now);
        timesShownByConcept.merge(concept.id(), 1, Integer::sum);
        observer.accept(concept, "accepted");
        return true;
    }

    /** How long after its last showing a word must wait, given how often it has been shown. */
    Duration gapBeforeRepeat(Concept concept) {
        if (concept.cooldownOverride().isPresent()) {
            return concept.cooldownOverride().get();
        }
        if (!config.features().growingGaps()) {
            return config.conceptCooldown();
        }
        int shown = timesShownByConcept.getOrDefault(concept.id(), 0);
        int doublings = Math.max(0, Math.min(shown - 1, 10));
        return Duration.ofMillis(Math.min(FIRST_GAP_MILLIS << doublings, MAX_GAP_MILLIS));
    }

    public Optional<ExposureView> currentExposure() {
        long now = clockMillis.getAsLong();
        clearExpired(now);
        if (activeExposure == null) {
            return Optional.empty();
        }
        return Optional.of(new ExposureView(activeExposure.concept(), opacity(activeExposure, now),
                now - activeExposure.startedAtMillis(), activeExposure.plan()));
    }

    public void reset() {
        activeExposure = null;
        lastShownByConcept.clear();
        timesShownByConcept.clear();
    }

    private void clearExpired(long now) {
        if (activeExposure != null && now >= activeExposure.expiresAtMillis()) {
            activeExposure = null;
        }
    }

    private static float opacity(ActiveExposure exposure, long now) {
        long fadeInElapsed = now - exposure.startedAtMillis();
        long fadeOutRemaining = exposure.expiresAtMillis() - now;
        float fadeIn = Math.min(1.0F, fadeInElapsed / (float) FADE_DURATION_MILLIS);
        float fadeOut = Math.min(1.0F, fadeOutRemaining / (float) FADE_DURATION_MILLIS);
        return Math.max(0.0F, Math.min(fadeIn, fadeOut));
    }

    private record ActiveExposure(Concept concept, long startedAtMillis, long expiresAtMillis, SpeechPlan plan) {
    }

    /** What the card needs: the word, its fade, how long it has been up, and which clip is playing. */
    public record ExposureView(Concept concept, float opacity, long elapsedMillis, SpeechPlan plan) {
    }
}
