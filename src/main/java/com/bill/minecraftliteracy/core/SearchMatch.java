package com.bill.minecraftliteracy.core;

import java.util.Collection;
import java.util.LinkedHashSet;
import java.util.Locale;
import java.util.Optional;
import java.util.Set;

/** Decides when the creative search text has found one of his words. */
public final class SearchMatch {
    static final int MIN_LETTERS = 2;

    private SearchMatch() {
    }

    public static String letters(String text) {
        StringBuilder builder = new StringBuilder();
        for (char character : text.toUpperCase(Locale.ROOT).toCharArray()) {
            if (character >= 'A' && character <= 'Z') {
                builder.append(character);
            }
        }
        return builder.toString();
    }

    /**
     * The visible word his typing points at: an exact match, or the only visible word that
     * starts with what he has typed so far. Nothing for very short or ambiguous text.
     */
    public static Optional<Concept> find(String searchText, Collection<Concept> visible) {
        String typed = letters(searchText);
        if (typed.length() < MIN_LETTERS) {
            return Optional.empty();
        }
        Set<Concept> starting = new LinkedHashSet<>();
        for (Concept concept : visible) {
            String word = letters(concept.word());
            if (word.equals(typed)) {
                return Optional.of(concept);
            }
            if (word.startsWith(typed)) {
                starting.add(concept);
            }
        }
        return starting.size() == 1 ? Optional.of(starting.iterator().next()) : Optional.empty();
    }
}
