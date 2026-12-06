package com.bill.minecraftliteracy.client;

import com.bill.minecraftliteracy.core.ExposureManager;
import com.bill.minecraftliteracy.core.TriggerType;
import com.bill.minecraftliteracy.core.VocabularyCatalog;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.minecraft.client.Minecraft;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
import net.minecraft.world.item.ItemStack;

import java.util.Objects;
import java.util.Optional;
import java.util.function.LongSupplier;
import java.util.function.Supplier;

public final class HotbarSelectionHandler implements ClientTickEvents.EndTick {
    private final Supplier<VocabularyCatalog> catalogSupplier;
    private final ExposureManager exposureManager;
    private final LiteracyAudioPlayer audioPlayer;
    private final HotbarSelectionTracker tracker;

    public HotbarSelectionHandler(
            Supplier<VocabularyCatalog> catalogSupplier,
            ExposureManager exposureManager,
            LiteracyAudioPlayer audioPlayer,
            LongSupplier clockMillis
    ) {
        this.catalogSupplier = Objects.requireNonNull(catalogSupplier, "catalogSupplier");
        this.exposureManager = Objects.requireNonNull(exposureManager, "exposureManager");
        this.audioPlayer = Objects.requireNonNull(audioPlayer, "audioPlayer");
        this.tracker = new HotbarSelectionTracker(clockMillis);
    }

    @Override
    public void onEndTick(Minecraft client) {
        if (client.player == null || client.level == null) {
            tracker.reset();
            return;
        }

        int selectedSlot = client.player.getInventory().getSelectedSlot();
        ItemStack selectedItem = client.player.getInventory().getSelectedItem();
        Optional<Identifier> selectedItemId = selectedItem.isEmpty()
                ? Optional.empty()
                : Optional.of(BuiltInRegistries.ITEM.getKey(selectedItem.getItem()));
        boolean eligible = client.gui.screen() == null && !client.player.isSpectator();

        tracker.observe(selectedSlot, selectedItemId, eligible)
                .flatMap(itemId -> catalogSupplier.get().lookup(TriggerType.HELD_ITEM, itemId))
                .ifPresent(concept -> {
                    if (exposureManager.tryExpose(concept)) {
                        audioPlayer.play(concept);
                    }
                });
    }

    public void reset() {
        tracker.reset();
    }
}
