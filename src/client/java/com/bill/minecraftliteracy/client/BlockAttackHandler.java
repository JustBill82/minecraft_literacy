package com.bill.minecraftliteracy.client;

import com.bill.minecraftliteracy.core.ExposureManager;
import com.bill.minecraftliteracy.core.TriggerType;
import com.bill.minecraftliteracy.core.VocabularyCatalog;
import net.fabricmc.fabric.api.event.player.AttackBlockCallback;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.level.Level;

import java.util.Objects;
import java.util.function.Supplier;

public final class BlockAttackHandler implements AttackBlockCallback {
    private final Supplier<VocabularyCatalog> catalogSupplier;
    private final ExposureManager exposureManager;
    private final LiteracyAudioPlayer audioPlayer;

    public BlockAttackHandler(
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
            BlockPos position,
            Direction direction
    ) {
        if (!level.isClientSide()
                || !player.isLocalPlayer()
                || player.isSpectator()
                || !level.isInWorldBounds(position)) {
            return InteractionResult.PASS;
        }

        Identifier blockId = BuiltInRegistries.BLOCK.getKey(level.getBlockState(position).getBlock());
        catalogSupplier.get()
                .lookup(TriggerType.ATTACK_BLOCK, blockId)
                .ifPresent(concept -> {
                    if (exposureManager.tryExpose(concept)) {
                        audioPlayer.play(concept);
                    }
                });
        return InteractionResult.PASS;
    }
}
