package com.bill.minecraftliteracy.core;

import net.minecraft.resources.Identifier;

import java.util.Objects;

public record AudioClip(String text, Identifier event) {
    public AudioClip {
        if (text == null || text.isBlank()) {
            throw new IllegalArgumentException("Audio clip text must not be blank");
        }
        Objects.requireNonNull(event, "event");
    }
}

