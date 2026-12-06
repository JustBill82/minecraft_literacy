package com.bill.minecraftliteracy.client;

import com.bill.minecraftliteracy.core.Concept;
import com.bill.minecraftliteracy.core.LiteracyConfig;
import com.bill.minecraftliteracy.core.TriggerType;
import com.bill.minecraftliteracy.core.VocabularyCatalog;
import com.bill.minecraftliteracy.logging.EventLog;
import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientLifecycleEvents;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.fabricmc.fabric.api.client.networking.v1.ClientPlayConnectionEvents;
import net.fabricmc.fabric.api.event.client.player.ClientPlayerBlockBreakEvents;
import net.fabricmc.fabric.api.event.player.AttackBlockCallback;
import net.fabricmc.fabric.api.event.player.AttackEntityCallback;
import net.fabricmc.fabric.api.event.player.UseBlockCallback;
import net.fabricmc.fabric.api.event.player.UseEntityCallback;
import net.fabricmc.fabric.api.event.player.UseItemCallback;
import net.fabricmc.loader.api.FabricLoader;
import net.minecraft.client.Minecraft;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.Level;
import org.slf4j.Logger;

import java.util.ArrayList;
import java.util.List;
import java.util.function.Supplier;

/** Local gameplay observations for parent review; independent of speech cooldowns and vocabulary coverage. */
public final class GameplayActionLogger {
    private final LiteracyConfig config;
    private final Supplier<VocabularyCatalog> catalog;
    private final EventLog log;
    private boolean active;
    private int selectedSlot = -1;
    private List<Slot> inventory = List.of();
    private String screen = "none";
    private String dimension = "";
    private long ticks;

    public GameplayActionLogger(LiteracyConfig config, Supplier<VocabularyCatalog> catalog, Logger logger) {
        this.config = config;
        this.catalog = catalog;
        this.log = new EventLog(FabricLoader.getInstance().getGameDir().resolve("logs/player_actions/literacy"), logger);
    }

    public void register() {
        if (!config.actionLoggingEnabled()) {
            return;
        }
        ClientPlayConnectionEvents.JOIN.register((handler, sender, client) -> start());
        ClientPlayConnectionEvents.DISCONNECT.register((handler, client) -> stop());
        ClientLifecycleEvents.CLIENT_STOPPING.register(client -> stop());
        ClientTickEvents.END_CLIENT_TICK.register(this::tick);
        AttackBlockCallback.EVENT.register((player, level, hand, position, direction) -> {
            if (local(player, level)) {
                action("attack_block", BuiltInRegistries.BLOCK.getKey(level.getBlockState(position).getBlock()), hand);
            }
            return InteractionResult.PASS;
        });
        AttackEntityCallback.EVENT.register((player, level, hand, target, hit) -> {
            if (local(player, level) && !(target instanceof Player)) {
                action("attack_entity", BuiltInRegistries.ENTITY_TYPE.getKey(target.getType()), hand);
            }
            return InteractionResult.PASS;
        });
        UseBlockCallback.EVENT.register((player, level, hand, hit) -> {
            if (local(player, level)) {
                action("use_block", BuiltInRegistries.BLOCK.getKey(level.getBlockState(hit.getBlockPos()).getBlock()), hand);
            }
            return InteractionResult.PASS;
        });
        UseEntityCallback.EVENT.register((player, level, hand, target, hit) -> {
            if (local(player, level) && !(target instanceof Player)) {
                action("use_entity", BuiltInRegistries.ENTITY_TYPE.getKey(target.getType()), hand);
            }
            return InteractionResult.PASS;
        });
        UseItemCallback.EVENT.register((player, level, hand) -> {
            if (local(player, level)) {
                action("use_item", BuiltInRegistries.ITEM.getKey(player.getItemInHand(hand).getItem()), hand);
            }
            return InteractionResult.PASS;
        });
        ClientPlayerBlockBreakEvents.AFTER.register((level, player, position, state) -> {
            if (local(player, level)) {
                action("block_broken", BuiltInRegistries.BLOCK.getKey(state.getBlock()), InteractionHand.MAIN_HAND);
            }
        });
    }

    private boolean local(Player player, Level level) {
        return active && level.isClientSide() && player != null && player.isLocalPlayer() && !player.isSpectator();
    }

    private void start() {
        JsonObject metadata = new JsonObject();
        metadata.addProperty("integration", "PAL-derived literacy observer");
        metadata.addProperty("minecraft_version", "26.2");
        metadata.addProperty("mod_version", FabricLoader.getInstance().getModContainer("literacy")
                .orElseThrow().getMetadata().getVersion().getFriendlyString());
        metadata.addProperty("audio_mode", config.audioMode().value());
        metadata.addProperty("display_duration_seconds", config.displayDuration().toSeconds());
        metadata.addProperty("concept_cooldown_seconds", config.conceptCooldown().toSeconds());
        metadata.addProperty("concept_count", catalog.get().concepts().size());
        log.start(metadata);
        active = true;
        selectedSlot = -1;
        inventory = List.of();
        screen = "none";
        dimension = "";
        ticks = 0;
    }

    private void stop() {
        active = false;
        log.close();
        inventory = List.of();
    }

    private void tick(Minecraft client) {
        if (!active || client.player == null || client.level == null) {
            return;
        }
        ticks++;
        String nextDimension = client.level.dimension().identifier().toString();
        if (!dimension.equals(nextDimension)) {
            dimension = nextDimension;
            log.log("dimension", "Entered dimension.", context());
        }
        String nextScreen = client.gui.screen() == null ? "none" : client.gui.screen().getClass().getSimpleName();
        if (!screen.equals(nextScreen)) {
            JsonObject data = context();
            data.addProperty("previous_screen", screen);
            data.addProperty("screen", nextScreen);
            log.log("screen_changed", "Game screen changed.", data);
            screen = nextScreen;
        }
        List<Slot> nextInventory = new ArrayList<>();
        for (int i = 0; i < client.player.getInventory().getContainerSize(); i++) {
            ItemStack stack = client.player.getInventory().getItem(i);
            nextInventory.add(new Slot(i, BuiltInRegistries.ITEM.getKey(stack.getItem()).toString(), stack.getCount()));
        }
        if (!inventory.equals(nextInventory)) {
            JsonObject data = context();
            data.addProperty("initial", inventory.isEmpty());
            JsonArray slots = new JsonArray();
            for (Slot slot : nextInventory) {
                if (slot.count() > 0) {
                    JsonObject value = new JsonObject();
                    value.addProperty("slot", slot.index());
                    value.addProperty("item_id", slot.item());
                    value.addProperty("count", slot.count());
                    slots.add(value);
                }
            }
            data.add("slots", slots);
            log.log("inventory_snapshot", "Player inventory changed (nonempty slots).", data);
            inventory = List.copyOf(nextInventory);
        }
        int nextSlot = client.player.getInventory().getSelectedSlot();
        if (selectedSlot != nextSlot) {
            JsonObject data = context();
            data.addProperty("previous_slot", selectedSlot < 0 ? 0 : selectedSlot + 1);
            data.addProperty("initial", selectedSlot < 0);
            log.log("hotbar_selected", "Selected hotbar slot (1–9).", data);
            selectedSlot = nextSlot;
        }
        if (ticks == 1 || ticks % 100 == 0) {
            JsonObject data = context();
            data.addProperty("health", client.player.getHealth());
            data.addProperty("food", client.player.getFoodData().getFoodLevel());
            data.addProperty("creative", client.player.getAbilities().instabuild);
            data.addProperty("flying", client.player.getAbilities().flying);
            data.addProperty("sprinting", client.player.isSprinting());
            log.log("player_state", "Sampled local player state.", data);
        }
    }

    private JsonObject context() {
        JsonObject data = new JsonObject();
        Minecraft client = Minecraft.getInstance();
        if (client.player != null) {
            data.addProperty("selected_slot", client.player.getInventory().getSelectedSlot() + 1);
            Identifier item = BuiltInRegistries.ITEM.getKey(client.player.getInventory().getSelectedItem().getItem());
            data.addProperty("selected_item_id", item.toString());
            catalog.get().lookup(TriggerType.HELD_ITEM, item)
                    .ifPresent(concept -> data.addProperty("selected_concept_id", concept.id()));
            data.addProperty("x", client.player.getX());
            data.addProperty("y", client.player.getY());
            data.addProperty("z", client.player.getZ());
        }
        data.addProperty("dimension", client.level == null ? dimension : client.level.dimension().identifier().toString());
        data.addProperty("screen", screen);
        return data;
    }

    private void action(String type, Identifier id, InteractionHand hand) {
        JsonObject data = context();
        data.addProperty("registry_id", id.toString());
        data.addProperty("held_item_id", BuiltInRegistries.ITEM.getKey(
                Minecraft.getInstance().player.getItemInHand(hand).getItem()).toString());
        data.addProperty("hand", hand == InteractionHand.MAIN_HAND ? "main" : "off");
        data.addProperty("observation", type.equals("block_broken") ? "client_block_break" : "attempt");
        log.log(type, "Local player action.", data);
    }

    public void observed(TriggerType type, Identifier id) {
        if (!active) {
            return;
        }
        JsonObject data = context();
        data.addProperty("registry_id", id.toString());
        data.addProperty("observation", type == TriggerType.SPAWN_ENTITY ? "correlated_entity_load"
                : type == TriggerType.PLACE_BLOCK ? "client_block_change" : "intentional_entity_use");
        log.log(type.serializedName() + "_observed", "Observed interaction target.", data);
    }

    /** The creative search text once he stops typing (his own typing, kept on this PC only). */
    public void inventorySearch(String text) {
        if (!active) {
            return;
        }
        JsonObject data = context();
        data.addProperty("search_text", text);
        log.log("inventory_search", "Creative search text settled.", data);
    }

    /** A click on an item in the creative grid. */
    public void inventoryTake(Identifier item, java.util.Optional<Concept> concept) {
        if (!active) {
            return;
        }
        JsonObject data = context();
        data.addProperty("item_id", item.toString());
        concept.ifPresent(value -> data.addProperty("concept_id", value.id()));
        log.log("inventory_take", "Clicked an item in the creative grid.", data);
    }

    public void exposure(Concept concept, String outcome) {
        if (!active) {
            return;
        }
        JsonObject data = context();
        data.addProperty("concept_id", concept.id());
        data.addProperty("word", concept.word());
        data.addProperty("outcome", outcome);
        data.addProperty("audio_mode", config.audioMode().value());
        log.log("literacy_exposure", "Literacy exposure decision; acceptance does not prove audio was heard.", data);
    }

    private record Slot(int index, String item, int count) { }
}
