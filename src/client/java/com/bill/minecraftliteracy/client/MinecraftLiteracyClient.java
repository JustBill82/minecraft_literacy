package com.bill.minecraftliteracy.client;

import com.bill.minecraftliteracy.core.ExposureManager;
import com.bill.minecraftliteracy.core.LetterTimings;
import com.bill.minecraftliteracy.core.LiteracyConfig;
import com.bill.minecraftliteracy.core.VocabularyCatalog;
import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientEntityEvents;
import net.fabricmc.fabric.api.client.networking.v1.ClientPlayConnectionEvents;
import net.fabricmc.fabric.api.client.rendering.v1.hud.HudElementRegistry;
import net.fabricmc.fabric.api.client.rendering.v1.hud.VanillaHudElements;
import net.fabricmc.fabric.api.client.screen.v1.ScreenEvents;
import net.fabricmc.fabric.api.event.player.AttackBlockCallback;
import net.fabricmc.fabric.api.event.player.AttackEntityCallback;
import net.fabricmc.fabric.api.event.player.UseBlockCallback;
import net.fabricmc.fabric.api.event.player.UseItemCallback;
import net.fabricmc.fabric.api.event.player.UseEntityCallback;
import net.fabricmc.fabric.api.resource.v1.ResourceLoader;
import net.minecraft.resources.Identifier;
import net.minecraft.server.packs.PackType;
import net.minecraft.util.Util;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.util.concurrent.atomic.AtomicReference;

public final class MinecraftLiteracyClient implements ClientModInitializer {
    public static final String MOD_ID = "literacy";
    private static final Logger LOGGER = LoggerFactory.getLogger(MOD_ID);

    private static final Identifier RELOAD_LISTENER_ID = Identifier.fromNamespaceAndPath(MOD_ID, "vocabulary_reload");
    private static final Identifier HUD_ELEMENT_ID = Identifier.fromNamespaceAndPath(MOD_ID, "word_card");
    private static final Identifier TIMINGS_LISTENER_ID = Identifier.fromNamespaceAndPath(MOD_ID, "timings_reload");

    @Override
    public void onInitializeClient() {
        LiteracyConfig config = LiteracyConfigStore.load(LOGGER);
        LiteracyAudioPlayer audioPlayer = new LiteracyAudioPlayer(config, LOGGER);
        AtomicReference<VocabularyCatalog> catalog = new AtomicReference<>(VocabularyCatalog.empty());
        GameplayActionLogger actionLogger = new GameplayActionLogger(config, catalog::get, LOGGER);
        actionLogger.register();
        ExposureManager exposureManager = new ExposureManager(config, Util::getMillis, actionLogger::exposure);

        AtomicReference<LetterTimings> timings = new AtomicReference<>(LetterTimings.empty());
        ResourceLoader.get(PackType.CLIENT_RESOURCES).registerReloadListener(
                RELOAD_LISTENER_ID,
                new VocabularyReloadListener(catalog::set, LOGGER)
        );
        ResourceLoader.get(PackType.CLIENT_RESOURCES).registerReloadListener(
                TIMINGS_LISTENER_ID,
                new LetterTimingsReloadListener(timings::set, LOGGER)
        );
        AttackBlockCallback.EVENT.register(new BlockAttackHandler(catalog::get, exposureManager, audioPlayer));
        AttackEntityCallback.EVENT.register(new EntityAttackHandler(catalog::get, exposureManager, audioPlayer));
        HotbarSelectionHandler hotbarSelectionHandler = new HotbarSelectionHandler(
                catalog::get,
                exposureManager,
                audioPlayer,
                Util::getMillis
        );
        ClientTickEvents.END_CLIENT_TICK.register(hotbarSelectionHandler);
        CreativeInteractionHandler creativeInteractions = new CreativeInteractionHandler(
                catalog::get, exposureManager, audioPlayer, Util::getMillis, actionLogger::observed);
        UseBlockCallback.EVENT.register(creativeInteractions);
        UseItemCallback.EVENT.register(creativeInteractions);
        UseEntityCallback.EVENT.register(creativeInteractions);
        ClientEntityEvents.ENTITY_LOAD.register(creativeInteractions);
        ClientTickEvents.END_CLIENT_TICK.register(creativeInteractions);
        LiteracyConfig.Features features = config.features();
        ScreenEvents.AFTER_INIT.register(new CreativeInventoryWatcher(
                catalog::get, exposureManager, audioPlayer, features, actionLogger, Util::getMillis));
        NameCard nameCard = new NameCard(catalog::get, exposureManager, audioPlayer, features.nameCard(), Util::getMillis);
        ClientTickEvents.END_CLIENT_TICK.register(nameCard);
        ClientPlayConnectionEvents.JOIN.register((handler, sender, client) -> {
            exposureManager.reset();
            hotbarSelectionHandler.reset();
            creativeInteractions.reset();
            nameCard.joined();
        });
        ClientPlayConnectionEvents.DISCONNECT.register((handler, client) -> {
            exposureManager.reset();
            hotbarSelectionHandler.reset();
            creativeInteractions.reset();
        });
        CardRenderer card = new CardRenderer(timings::get, features.letterGlow());
        HudElementRegistry.attachElementBefore(
                VanillaHudElements.CHAT,
                HUD_ELEMENT_ID,
                new LiteracyHud(exposureManager, card)
        );
        ScreenEvents.AFTER_INIT.register(new ScreenCardOverlay(exposureManager, card));

        LOGGER.info("Minecraft Literacy Overlay initialized with {} second concept cooldown",
                config.conceptCooldown().toSeconds());
    }
}
