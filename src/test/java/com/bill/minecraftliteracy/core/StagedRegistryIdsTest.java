package com.bill.minecraftliteracy.core;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import net.minecraft.SharedConstants;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
import net.minecraft.server.Bootstrap;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.function.Executable;

import java.io.IOException;
import java.io.Reader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertAll;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

final class StagedRegistryIdsTest {
    private static final Path PACKS_DIRECTORY = Path.of("content_staging", "packs");

    @Test
    void everyStagedTriggerNamesARealMinecraftObject() throws IOException {
        SharedConstants.tryDetectVersion();
        Bootstrap.bootStrap();

        List<Path> packPaths;
        try (var paths = Files.list(PACKS_DIRECTORY)) {
            packPaths = paths
                    .filter(path -> path.getFileName().toString().endsWith(".json"))
                    .sorted()
                    .toList();
        }
        assertFalse(packPaths.isEmpty(), "No staged content packs were found");

        List<Executable> registryChecks = new ArrayList<>();
        for (Path packPath : packPaths) {
            try (Reader reader = Files.newBufferedReader(packPath, StandardCharsets.UTF_8)) {
                JsonObject pack = JsonParser.parseReader(reader).getAsJsonObject();
                for (JsonElement conceptElement : pack.getAsJsonArray("concepts")) {
                    JsonObject concept = conceptElement.getAsJsonObject();
                    for (JsonElement triggerElement : concept.getAsJsonArray("triggers")) {
                        JsonObject trigger = triggerElement.getAsJsonObject();
                        String triggerType = trigger.get("type").getAsString();
                        Registry<?> registry = registryFor(triggerType);
                        for (JsonElement registryIdElement : trigger.getAsJsonArray("registry_ids")) {
                            String rawRegistryId = registryIdElement.getAsString();
                            String location = location(packPath, concept, triggerType, rawRegistryId);
                            registryChecks.add(() -> {
                                Identifier registryId = Identifier.tryParse(rawRegistryId);
                                assertNotNull(
                                        registryId,
                                        () -> location + " is not a valid identifier"
                                );
                                assertTrue(
                                        registry.containsKey(registryId),
                                        () -> location + " is not in Minecraft 26.2"
                                );
                            });
                        }
                    }
                }
            }
        }
        assertAll("Every staged trigger must name a real Minecraft object", registryChecks);
    }

    private static Registry<?> registryFor(String triggerType) {
        return switch (triggerType) {
            case "attack_block", "use_block" -> BuiltInRegistries.BLOCK;
            case "attack_entity", "use_entity" -> BuiltInRegistries.ENTITY_TYPE;
            case "held_item", "pickup_item" -> BuiltInRegistries.ITEM;
            default -> throw new AssertionError("Unsupported staged trigger type: " + triggerType);
        };
    }

    private static String location(
            Path packPath,
            JsonObject concept,
            String triggerType,
            String registryId
    ) {
        return packPath + " / " + concept.get("id").getAsString() + " / " + triggerType + " / " + registryId;
    }
}
