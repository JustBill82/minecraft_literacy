package com.bill.minecraftliteracy.core;

import net.minecraft.resources.Identifier;
import org.junit.jupiter.api.Test;

import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.atomic.AtomicLong;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

final class ExposureManagerTest {
    private static final LiteracyConfig.Features FLAT = new LiteracyConfig.Features(true, true, true, 8, false, "");
    private final AtomicLong clock = new AtomicLong();

    @Test
    void growingGapsDoubleWithEachShowingAndCapAtTenMinutes() {
        ExposureManager manager = new ExposureManager(LiteracyConfig.DEFAULT, clock::get);
        Concept zombie = concept("zombie");
        long[] expectedGaps = {30_000, 60_000, 120_000, 240_000, 480_000, 600_000, 600_000};
        long now = 0;
        for (long gap : expectedGaps) {
            clock.set(now);
            assertTrue(manager.tryExpose(zombie));
            clock.set(now + gap - 1);
            assertFalse(manager.tryExpose(zombie));
            now += gap;
        }
        manager.reset();
        clock.set(now);
        assertTrue(manager.tryExpose(zombie));
        clock.set(now + 30_000);
        assertTrue(manager.tryExpose(zombie));
    }

    @Test
    void reportsWhichClipTheCardIsPlayingAndHowLongItHasBeenUp() {
        ExposureManager manager = new ExposureManager(LiteracyConfig.DEFAULT, clock::get);
        assertTrue(manager.tryExpose(concept("rock"), true));
        clock.set(1_500);
        ExposureManager.ExposureView view = manager.currentExposure().orElseThrow();
        assertEquals(SpeechPlan.WORD, view.plan());
        assertEquals(1_500, view.elapsedMillis());
    }

    @Test
    void reportsAcceptanceAndSuppressionWithoutReplayingRequests() {
        var decisions = new java.util.ArrayList<String>();
        ExposureManager manager = new ExposureManager(LiteracyConfig.DEFAULT, clock::get,
                (concept, outcome) -> decisions.add(concept.id() + ":" + outcome));
        assertTrue(manager.tryExpose(concept("rock")));
        assertFalse(manager.tryExpose(concept("tree")));
        clock.set(8_000);
        assertFalse(manager.tryExpose(concept("rock")));
        assertTrue(manager.currentExposure().isEmpty());
        assertEquals(List.of("rock:accepted", "tree:active_card", "rock:cooldown"), decisions);
    }

    @Test
    void doesNotReplaceAnActiveExposureAndAllowsTheNextAtExpiry() {
        ExposureManager manager = new ExposureManager(
                new LiteracyConfig(Duration.ofSeconds(8), Duration.ofSeconds(60)),
                clock::get
        );

        assertTrue(manager.tryExpose(concept("rock")));
        clock.set(7_999);
        assertFalse(manager.tryExpose(concept("tree")));
        clock.set(8_000);
        assertTrue(manager.tryExpose(concept("tree")));
        assertEquals("tree", manager.currentExposure().orElseThrow().concept().id());
    }

    @Test
    void enforcesTheConceptCooldownAtItsExactBoundary() {
        ExposureManager manager = new ExposureManager(
                new LiteracyConfig(Duration.ofSeconds(8), Duration.ofSeconds(60)).withFeatures(FLAT),
                clock::get
        );
        Concept rock = concept("rock");

        assertTrue(manager.tryExpose(rock));
        clock.set(59_999);
        assertFalse(manager.tryExpose(rock));
        clock.set(60_000);
        assertTrue(manager.tryExpose(rock));
    }

    @Test
    void usesAConceptCooldownOverride() {
        ExposureManager manager = new ExposureManager(
                new LiteracyConfig(Duration.ofSeconds(8), Duration.ofMinutes(1)),
                clock::get
        );
        Concept rock = concept("rock", Optional.of(Duration.ofSeconds(9)));

        assertTrue(manager.tryExpose(rock));
        clock.set(8_999);
        assertFalse(manager.tryExpose(rock));
        clock.set(9_000);
        assertTrue(manager.tryExpose(rock));
    }

    @Test
    void resetClearsTheCardAndCooldownHistory() {
        ExposureManager manager = new ExposureManager(LiteracyConfig.DEFAULT, clock::get);
        Concept rock = concept("rock");

        assertTrue(manager.tryExpose(rock));
        manager.reset();

        assertTrue(manager.currentExposure().isEmpty());
        assertTrue(manager.tryExpose(rock));
    }

    @Test
    void fadesAtTheStartAndEndOfTheCard() {
        ExposureManager manager = new ExposureManager(
                new LiteracyConfig(Duration.ofSeconds(8), Duration.ZERO),
                clock::get
        );
        assertTrue(manager.tryExpose(concept("rock")));

        assertEquals(0.0F, manager.currentExposure().orElseThrow().opacity());
        clock.set(250);
        assertEquals(1.0F, manager.currentExposure().orElseThrow().opacity());
        clock.set(7_875);
        assertEquals(0.5F, manager.currentExposure().orElseThrow().opacity());
        clock.set(8_000);
        assertTrue(manager.currentExposure().isEmpty());
    }

    @Test
    void keepsALongClipsCardUpForItsDisplayOverrideButNeverShortensTheConfiguredCard() {
        ExposureManager manager = new ExposureManager(
                new LiteracyConfig(Duration.ofSeconds(8), Duration.ofSeconds(60)),
                clock::get
        );
        Concept longWord = withDisplay(concept("zombified_piglin"), Duration.ofSeconds(10));
        assertTrue(manager.tryExpose(longWord));
        clock.set(9_999);
        assertFalse(manager.tryExpose(concept("rock")));
        clock.set(10_000);
        assertTrue(manager.tryExpose(withDisplay(concept("tree"), Duration.ofSeconds(8))));
        clock.set(17_999);
        assertTrue(manager.currentExposure().isPresent());
        clock.set(18_000);
        assertTrue(manager.currentExposure().isEmpty());
    }

    private static Concept withDisplay(Concept concept, Duration display) {
        return new Concept(concept.id(), concept.word(), concept.spelling(), concept.cooldownOverride(),
                Optional.of(display), concept.audio());
    }

    private static Concept concept(String id) {
        return concept(id, Optional.empty());
    }

    private static Concept concept(String id, Optional<Duration> cooldownOverride) {
        String word = id.toUpperCase();
        List<String> spelling = word.chars().mapToObj(character -> Character.toString(character)).toList();
        return new Concept(
                id,
                word,
                spelling,
                cooldownOverride,
                Map.of(
                        "word", new AudioClip(word, Identifier.parse("literacy:word." + id)),
                        "spelling", new AudioClip(word, Identifier.parse("literacy:spelling." + id)),
                        "combined", new AudioClip(word, Identifier.parse("literacy:combined." + id))
                )
        );
    }
}
