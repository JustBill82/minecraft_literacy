package com.bill.minecraftliteracy.core;

import net.minecraft.resources.Identifier;
import org.junit.jupiter.api.Test;

import java.io.StringReader;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.Optional;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

final class TeachingRulesTest {
    private static final LiteracyConfig DEFAULT = LiteracyConfig.DEFAULT;

    @Test
    void longWordsAreSpokenWithoutLettersAndTheParentCanChangeTheLimit() {
        assertEquals(SpeechPlan.COMBINED, SpeechPlan.choose(concept("PILLAGER"), DEFAULT, false));
        assertEquals(SpeechPlan.WORD, SpeechPlan.choose(concept("VINDICATOR"), DEFAULT, false));
        assertEquals(SpeechPlan.WORD, SpeechPlan.choose(concept("COW"), DEFAULT, true));
        LiteracyConfig spellEverything = DEFAULT.withFeatures(
                new LiteracyConfig.Features(true, true, true, 0, true, ""));
        assertEquals(SpeechPlan.COMBINED, SpeechPlan.choose(concept("ZOMBIFIEDPIGLIN"), spellEverything, false));
        LiteracyConfig wordMode = new LiteracyConfig(Duration.ofSeconds(8), Duration.ofSeconds(60), 0.75F,
                LiteracyConfig.AudioMode.WORD);
        assertEquals(SpeechPlan.WORD, SpeechPlan.choose(concept("COW"), wordMode, false));
    }

    @Test
    void letterTimingsCountLettersSpokenAndFinishAtTheEnd() {
        LetterTimings timings = LetterTimings.parse(new StringReader(
                "{\"rock\": {\"letters_ms\": [776, 1450, 1995, 2540], \"end_ms\": 2742}}"));
        assertEquals(0, timings.lettersStarted("rock", 0));
        assertEquals(0, timings.lettersStarted("rock", 775));
        assertEquals(1, timings.lettersStarted("rock", 776));
        assertEquals(4, timings.lettersStarted("rock", 2600));
        assertEquals(5, timings.lettersStarted("rock", 2742));
        assertEquals(-1, timings.lettersStarted("cow", 1000));
    }

    @Test
    void searchFindsAWordOnlyWhenTheTypingPointsAtOne() {
        Concept pig = concept("PIG");
        Concept piglin = concept("PIGLIN");
        Concept pillager = concept("PILLAGER");
        List<Concept> visible = List.of(pig, piglin, pillager);
        assertTrue(SearchMatch.find("p", visible).isEmpty());
        assertTrue(SearchMatch.find("pi", visible).isEmpty());
        assertEquals(Optional.of(pig), SearchMatch.find("pig", visible));
        assertEquals(Optional.of(piglin), SearchMatch.find("pigl", visible));
        assertEquals(Optional.of(pillager), SearchMatch.find("PIL", visible));
        assertEquals(Optional.of(piglin), SearchMatch.find("Pig lin!", visible));
        assertTrue(SearchMatch.find("zz", visible).isEmpty());
    }

    @Test
    void slotHitTestUsesTheCenteredContainerCorner() {
        int left = SlotGeometry.left(427, SlotGeometry.CREATIVE_WIDTH);
        int top = SlotGeometry.top(240, SlotGeometry.CREATIVE_HEIGHT);
        assertEquals(116, left);
        assertEquals(52, top);
        assertTrue(SlotGeometry.contains(left, top, 9, 18, left + 9, top + 18));
        assertTrue(SlotGeometry.contains(left, top, 9, 18, left + 24.9, top + 34.9));
        assertFalse(SlotGeometry.contains(left, top, 9, 18, left + 26, top + 18));
    }

    @Test
    void featureSwitchesParseWithDefaultsAndRoundTrip() {
        LiteracyConfig old = LiteracyConfig.parse(new StringReader("{\"audio_volume\": 0.5}"));
        assertEquals(LiteracyConfig.Features.DEFAULT, old.features());
        LiteracyConfig custom = LiteracyConfig.parse(new StringReader("""
                {"typing_letters": false, "inventory_words": false, "letter_glow": false,
                 "spell_up_to_letters": 6, "growing_gaps": false, "name_card": ""}
                """));
        assertEquals(new LiteracyConfig.Features(false, false, false, 6, false, ""), custom.features());
        assertEquals(custom, LiteracyConfig.parse(new StringReader(custom.toJson().toString())));
    }

    private static Concept concept(String word) {
        String id = word.toLowerCase();
        List<String> spelling = word.chars().mapToObj(character -> Character.toString(character)).toList();
        return new Concept(id, word, spelling, Optional.empty(), Map.of(
                "word", new AudioClip(word, Identifier.parse("literacy:word." + id)),
                "spelling", new AudioClip(word, Identifier.parse("literacy:spelling." + id)),
                "combined", new AudioClip(word, Identifier.parse("literacy:combined." + id))));
    }
}
