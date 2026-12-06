package com.bill.minecraftliteracy.client;

import com.bill.minecraftliteracy.core.ExposureManager;
import com.bill.minecraftliteracy.core.TriggerType;
import com.bill.minecraftliteracy.core.VocabularyCatalog;
import net.fabricmc.fabric.api.event.player.AttackEntityCallback;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.level.Level;
import net.minecraft.world.phys.EntityHitResult;

import java.util.Objects;
import java.util.function.Supplier;

public final class EntityAttackHandler implements AttackEntityCallback {
    private final Supplier<VocabularyCatalog> catalogSupplier;
    private final ExposureManager exposureManager;
    private final LiteracyAudioPlayer audioPlayer;

    public EntityAttackHandler(
            Supplier<VocabularyCatalog> catalogSupplier,
            ExposureManager exposureManager,
            LiteracyAudioPlayer audioPlayer
    ) {
        this.catalogSupplier = Objects.requireNonNull(catalogSupplier, "catalogSupplier");
        this.exposureManager = Objects.requireNonNull(exposureManager, "exposureManager");
        this.audioPlayer = Objects.requireNonNull(audioPlayer, "audioPlayer");
    }

    @Override
    public InteractionResult interact(
            Player player,
            Level level,
            InteractionHand hand,
            Entity target,
            EntityHitResult hitResult
    ) {
        if (!level.isClientSide()
                || !player.isLocalPlayer()
                || player.isSpectator()
                || target == null
                || target instanceof Player) {
            return InteractionResult.PASS;
        }

        Identifier entityId = BuiltInRegistries.ENTITY_TYPE.getKey(target.getType());
        catalogSupplier.get()
                .lookup(TriggerType.ATTACK_ENTITY, entityId)
                .ifPresent(concept -> {
                    if (exposureManager.tryExpose(concept)) {
                        audioPlayer.play(concept);
                    }
                });
        return InteractionResult.PASS;
    }
}
