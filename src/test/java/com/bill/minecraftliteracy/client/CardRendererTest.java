package com.bill.minecraftliteracy.client;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotEquals;

final class CardRendererTest {
    private static final int GOLD = CardRenderer.letterColor(0, -1, 4);
    private static final int WHITE = CardRenderer.letterColor(1, -1, 4);

    @Test
    void firstLetterIsGoldAndTheRestWhiteWhenNothingIsBeingSpelled() {
        assertNotEquals(GOLD, WHITE);
        for (int started : new int[] {-1, 0, 5}) {
            assertEquals(GOLD, CardRenderer.letterColor(0, started, 4));
            assertEquals(WHITE, CardRenderer.letterColor(3, started, 4));
        }
    }

    @Test
    void theLetterBeingSpokenStandsOutAndLaterLettersWait() {
        int speaking = CardRenderer.letterColor(1, 2, 4);
        int waiting = CardRenderer.letterColor(2, 2, 4);
        assertNotEquals(WHITE, speaking);
        assertNotEquals(WHITE, waiting);
        assertNotEquals(speaking, waiting);
        assertEquals(GOLD, CardRenderer.letterColor(0, 2, 4));
        assertEquals(speaking, CardRenderer.letterColor(3, 4, 4));
    }
}
