package com.bill.minecraftliteracy.client;

import com.bill.minecraftliteracy.core.LiteracyConfig;
import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import net.fabricmc.loader.api.FabricLoader;
import org.slf4j.Logger;

import java.io.IOException;
import java.io.Reader;
import java.io.Writer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;

public final class LiteracyConfigStore {
    private static final Gson GSON = new GsonBuilder().setPrettyPrinting().create();
    private static final String CONFIG_FILE_NAME = "literacy.json";

    private LiteracyConfigStore() {
    }

    public static LiteracyConfig load(Logger logger) {
        Path configPath = FabricLoader.getInstance().getConfigDir().resolve(CONFIG_FILE_NAME);
        try {
            if (Files.notExists(configPath)) {
                writeDefaults(configPath);
                logger.info("Created default literacy config at {}", configPath);
                return LiteracyConfig.DEFAULT;
            }

            LiteracyConfig config;
            try (Reader reader = Files.newBufferedReader(configPath, StandardCharsets.UTF_8)) {
                config = LiteracyConfig.parse(reader);
            }
            addMissingKeys(configPath, config, logger);
            return config;
        } catch (IOException | RuntimeException exception) {
            logger.warn("Could not read {}. Using default literacy settings.", configPath, exception);
            return LiteracyConfig.DEFAULT;
        }
    }

    /** Older files gain newly added switches with their current values, so every setting is visible. */
    private static void addMissingKeys(Path configPath, LiteracyConfig config, Logger logger) throws IOException {
        JsonObject existing;
        try (Reader reader = Files.newBufferedReader(configPath, StandardCharsets.UTF_8)) {
            existing = JsonParser.parseReader(reader).getAsJsonObject();
        }
        JsonObject complete = config.toJson();
        if (existing.keySet().containsAll(complete.keySet())) {
            return;
        }
        for (String key : complete.keySet()) {
            if (!existing.has(key)) {
                existing.add(key, complete.get(key));
            }
        }
        try (Writer writer = Files.newBufferedWriter(configPath, StandardCharsets.UTF_8)) {
            GSON.toJson(existing, writer);
            writer.write(System.lineSeparator());
        }
        logger.info("Added new literacy settings to {}", configPath);
    }

    private static void writeDefaults(Path configPath) throws IOException {
        Files.createDirectories(configPath.getParent());
        try (Writer writer = Files.newBufferedWriter(configPath, StandardCharsets.UTF_8)) {
            GSON.toJson(LiteracyConfig.DEFAULT.toJson(), writer);
            writer.write(System.lineSeparator());
        }
    }
}
