package com.bill.minecraftliteracy.core;

/** Which packaged clip an accepted word plays. */
public enum SpeechPlan {
    COMBINED("combined"),
    WORD("word");

    private final String clipName;

    SpeechPlan(String clipName) {
        this.clipName = clipName;
    }

    public String clipName() {
        return clipName;
    }

    /**
     * Word then letters by default. Word only when the parent chose it, when the caller asks
     * (he is busy typing), or when the word is longer than the spell-aloud limit.
     */
    public static SpeechPlan choose(Concept concept, LiteracyConfig config, boolean wordOnlyRequested) {
        int limit = config.features().spellUpToLetters();
        boolean tooLong = limit > 0 && concept.spelling().size() > limit;
        if (wordOnlyRequested || tooLong || config.audioMode() == LiteracyConfig.AudioMode.WORD) {
            return WORD;
        }
        return COMBINED;
    }
}
