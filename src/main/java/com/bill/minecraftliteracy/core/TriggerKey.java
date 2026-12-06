package com.bill.minecraftliteracy.core;

import net.minecraft.resources.Identifier;

import java.util.Objects;

public record TriggerKey(TriggerType type, Identifier registryId) {
    public TriggerKey {
        Objects.requireNonNull(type, "type");
        Objects.requireNonNull(registryId, "registryId");
    }
}

