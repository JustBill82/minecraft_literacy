package com.bill.minecraftliteracy.client;

import com.bill.minecraftliteracy.core.Concept;
import com.bill.minecraftliteracy.core.ExposureManager;
import com.bill.minecraftliteracy.core.LetterTimings;
import com.bill.minecraftliteracy.core.SpeechPlan;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphicsExtractor;

import java.util.List;
import java.util.function.Supplier;

/**
 * Draws the word card. Shared by the HUD and by open screens so every card feature lives here.
 * The first letter is gold; while letters are being spoken, each one brightens in turn.
 */
public final class CardRenderer {
    private static final int WORD_SCALE = 2;
    private static final int HORIZONTAL_PADDING = 10;
    private static final int VERTICAL_PADDING = 7;
    private static final int LINE_GAP = 4;
    private static final String LETTER_GAP = "  ";
    private static final int GOLD_RGB = 0x00FFD66B;
    private static final int WHITE_RGB = 0x00FFFFFF;
    private static final int SPEAKING_RGB = 0x0080F0FF;
    private static final int WAITING_RGB = 0x00808088;
    private static final int BACKGROUND_RGB = 0x00101014;

    private final Supplier<LetterTimings> timings;
    private final boolean letterGlow;

    public CardRenderer(Supplier<LetterTimings> timings, boolean letterGlow) {
        this.timings = timings;
        this.letterGlow = letterGlow;
    }

    public void render(GuiGraphicsExtractor graphics, ExposureManager.ExposureView view) {
        int textAlpha = Math.round(255 * view.opacity());
        if (textAlpha <= 0) {
            return;
        }

        Font font = Minecraft.getInstance().font;
        Concept concept = view.concept();
        String word = concept.word();
        List<String> letters = concept.spelling();
        String spelling = String.join(LETTER_GAP, letters);

        int wordWidth = font.width(word) * WORD_SCALE;
        int spellingWidth = font.width(spelling);
        int contentWidth = Math.max(wordWidth, spellingWidth);
        int cardWidth = contentWidth + HORIZONTAL_PADDING * 2;
        int cardHeight = font.lineHeight * WORD_SCALE + LINE_GAP + font.lineHeight + VERTICAL_PADDING * 2;
        int left = (graphics.guiWidth() - cardWidth) / 2;
        int top = Math.max(12, graphics.guiHeight() / 8);

        int backgroundAlpha = Math.round(180 * view.opacity());
        graphics.fill(left, top, left + cardWidth, top + cardHeight, argb(backgroundAlpha, BACKGROUND_RGB));

        int wordX = (graphics.guiWidth() - wordWidth) / 2;
        int wordY = top + VERTICAL_PADDING;
        graphics.pose().pushMatrix();
        graphics.pose().scale(WORD_SCALE, WORD_SCALE);
        graphics.text(font, word, Math.round(wordX / (float) WORD_SCALE), Math.round(wordY / (float) WORD_SCALE),
                argb(textAlpha, GOLD_RGB), true);
        graphics.pose().popMatrix();

        int started = letterGlow && view.plan() == SpeechPlan.COMBINED
                ? timings.get().lettersStarted(concept.id(), view.elapsedMillis())
                : -1;
        int x = (graphics.guiWidth() - spellingWidth) / 2;
        int y = wordY + font.lineHeight * WORD_SCALE + LINE_GAP;
        for (int i = 0; i < letters.size(); i++) {
            graphics.text(font, letters.get(i), x, y, argb(textAlpha, letterColor(i, started, letters.size())), true);
            x += font.width(letters.get(i) + LETTER_GAP);
        }
    }

    /** {@code started} is -1 without glow, 0 before the letters begin, then counts letters spoken so far. */
    static int letterColor(int index, int started, int count) {
        boolean spelling = started > 0 && started <= count;
        if (spelling && index == started - 1) {
            return SPEAKING_RGB;
        }
        if (spelling && index >= started) {
            return WAITING_RGB;
        }
        return index == 0 ? GOLD_RGB : WHITE_RGB;
    }

    private static int argb(int alpha, int rgb) {
        return (alpha << 24) | rgb;
    }
}
