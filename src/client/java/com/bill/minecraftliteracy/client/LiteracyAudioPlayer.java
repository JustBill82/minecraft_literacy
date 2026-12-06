package com.bill.minecraftliteracy.client;

import com.bill.minecraftliteracy.core.AudioClip;
import com.bill.minecraftliteracy.core.Concept;
import com.bill.minecraftliteracy.core.LiteracyConfig;
import com.bill.minecraftliteracy.core.SpeechPlan;
import net.minecraft.client.Minecraft;
import net.minecraft.client.resources.sounds.SimpleSoundInstance;
import net.minecraft.client.sounds.SoundManager;
import net.minecraft.resources.Identifier;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.sounds.SoundSource;
import org.slf4j.Logger;

import java.util.Objects;

public final class LiteracyAudioPlayer {
    private final LiteracyConfig config;
    private final Logger logger;
    private Identifier lastEvent;
    private Identifier lastLetter;

    public LiteracyAudioPlayer(LiteracyConfig config, Logger logger) {
        this.config = Objects.requireNonNull(config, "config");
        this.logger = Objects.requireNonNull(logger, "logger");
    }

    public void play(Concept concept) {
        play(concept, false);
    }

    /** Plays the clip {@link SpeechPlan} picks; the card makes the same choice for its letter glow. */
    public void play(Concept concept, boolean wordOnly) {
        AudioClip clip = concept.audio().get(SpeechPlan.choose(concept, config, wordOnly).clipName());
        if (clip == null) {
            return;
        }
        try {
            SoundManager sounds = Minecraft.getInstance().getSoundManager();
            if (lastEvent != null) {
                sounds.stop(lastEvent, SoundSource.UI);
            }
            sounds.play(SimpleSoundInstance.forUI(
                    SoundEvent.createVariableRangeEvent(clip.event()),
                    1.0F,
                    config.audioVolume()
            ));
            lastEvent = clip.event();
        } catch (RuntimeException exception) {
            logger.warn("Literacy audio failed for concept {}; the card will still show.", concept.id(), exception);
        }
    }

    /** Says one letter name from the approved A–Z set; a new letter cuts off the previous one. */
    public void playLetter(char letter) {
        char lower = Character.toLowerCase(letter);
        if (lower < 'a' || lower > 'z') {
            return;
        }
        Identifier event = Identifier.fromNamespaceAndPath(MinecraftLiteracyClient.MOD_ID, "letter." + lower);
        try {
            SoundManager sounds = Minecraft.getInstance().getSoundManager();
            if (lastLetter != null) {
                sounds.stop(lastLetter, SoundSource.UI);
            }
            sounds.play(SimpleSoundInstance.forUI(SoundEvent.createVariableRangeEvent(event), 1.0F, config.audioVolume()));
            lastLetter = event;
        } catch (RuntimeException exception) {
            logger.warn("Letter sound {} failed.", lower, exception);
        }
    }
}
