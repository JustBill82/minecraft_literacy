package com.bill.minecraftliteracy.core;

import com.google.gson.GsonBuilder;
import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import net.minecraft.SharedConstants;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
import net.minecraft.server.Bootstrap;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.SpawnEggItem;
import org.junit.jupiter.api.Test;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;

final class DumpMinecraftRegistriesTest {
    private static final Path OUTPUT = Path.of("build", "minecraft-registries.json");

    @Test
    void dumpBlockItemAndEntityIds() throws IOException {
        SharedConstants.tryDetectVersion();
        Bootstrap.bootStrap();

        JsonObject dump = new JsonObject();
        dump.add("blocks", ids(BuiltInRegistries.BLOCK));
        dump.add("items", ids(BuiltInRegistries.ITEM));
        dump.add("entity_types", ids(BuiltInRegistries.ENTITY_TYPE));
        JsonObject blockItems = new JsonObject();
        BuiltInRegistries.BLOCK.forEach(block -> {
            if (block.asItem() != Items.AIR) {
                blockItems.addProperty(BuiltInRegistries.BLOCK.getKey(block).toString(),
                        BuiltInRegistries.ITEM.getKey(block.asItem()).toString());
            }
        });
        dump.add("block_items", blockItems);
        JsonObject spawnEggs = new JsonObject();
        BuiltInRegistries.ITEM.forEach(item -> {
            if (item instanceof SpawnEggItem) {
                Identifier itemId = BuiltInRegistries.ITEM.getKey(item);
                Identifier entityId = Identifier.fromNamespaceAndPath(itemId.getNamespace(),
                        itemId.getPath().replaceFirst("_spawn_egg$", ""));
                if (BuiltInRegistries.ENTITY_TYPE.containsKey(entityId)) {
                    spawnEggs.addProperty(itemId.toString(), entityId.toString());
                }
            }
        });
        dump.add("spawn_eggs", spawnEggs);

        Files.createDirectories(OUTPUT.getParent());
        Files.writeString(OUTPUT, new GsonBuilder().setPrettyPrinting().create().toJson(dump) + "\n", StandardCharsets.UTF_8);
    }

    private static JsonArray ids(Registry<?> registry) {
        List<String> values = new ArrayList<>();
        for (Identifier id : registry.keySet()) {
            values.add(id.toString());
        }
        values.sort(Comparator.naturalOrder());
        JsonArray array = new JsonArray();
        for (String value : values) {
            array.add(value);
        }
        return array;
    }
}
