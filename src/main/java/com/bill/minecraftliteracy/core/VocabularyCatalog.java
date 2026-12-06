package com.bill.minecraftliteracy.core;

import net.minecraft.resources.Identifier;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;

public final class VocabularyCatalog {
    private static final VocabularyCatalog EMPTY = new VocabularyCatalog(List.of(), Map.of());

    private final List<Concept> concepts;
    private final Map<TriggerKey, Concept> triggerIndex;

    VocabularyCatalog(List<Concept> concepts, Map<TriggerKey, Concept> triggerIndex) {
        this.concepts = List.copyOf(concepts);
        this.triggerIndex = Map.copyOf(new LinkedHashMap<>(triggerIndex));
    }

    public static VocabularyCatalog empty() {
        return EMPTY;
    }

    public List<Concept> concepts() {
        return concepts;
    }

    public Set<TriggerKey> triggerKeys() {
        return triggerIndex.keySet();
    }

    public Optional<Concept> byId(String id) {
        return concepts.stream().filter(concept -> concept.id().equals(id)).findFirst();
    }

    public Optional<Concept> lookup(TriggerType type, Identifier registryId) {
        return Optional.ofNullable(triggerIndex.get(new TriggerKey(type, registryId)));
    }
}

