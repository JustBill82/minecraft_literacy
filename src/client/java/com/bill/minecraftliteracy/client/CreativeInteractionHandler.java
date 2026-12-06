package com.bill.minecraftliteracy.client;

import com.bill.minecraftliteracy.core.ExposureManager;
import com.bill.minecraftliteracy.core.TriggerType;
import com.bill.minecraftliteracy.core.VocabularyCatalog;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientEntityEvents;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.fabricmc.fabric.api.event.player.UseBlockCallback;
import net.fabricmc.fabric.api.event.player.UseItemCallback;
import net.fabricmc.fabric.api.event.player.UseEntityCallback;
import net.minecraft.client.Minecraft;
import net.minecraft.client.multiplayer.ClientLevel;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.SpawnEggItem;
import net.minecraft.world.item.context.BlockPlaceContext;
import net.minecraft.world.item.context.UseOnContext;
import net.minecraft.world.level.ClipContext;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.Spawner;
import net.minecraft.world.level.block.LiquidBlock;
import net.minecraft.world.phys.EntityHitResult;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.HitResult;
import net.minecraft.world.phys.Vec3;

import java.util.function.LongSupplier;
import java.util.function.BiConsumer;
import java.util.function.Supplier;

/** Observation only: vanilla owns placement, spawning, feeding, shearing, and lead behavior. */
public final class CreativeInteractionHandler implements UseBlockCallback, UseItemCallback,
        UseEntityCallback, ClientTickEvents.EndTick, ClientEntityEvents.Load {
    private final Supplier<VocabularyCatalog> catalog;
    private final ExposureManager exposures;
    private final LiteracyAudioPlayer audio;
    private final SpawnObservationTracker spawns;
    private final PlacementObservationTracker placements = new PlacementObservationTracker();
    private Level observedLevel;
    private final BiConsumer<TriggerType, Identifier> observer;

    public CreativeInteractionHandler(Supplier<VocabularyCatalog> catalog, ExposureManager exposures,
                                      LiteracyAudioPlayer audio, LongSupplier clock, BiConsumer<TriggerType, Identifier> observer) {
        this.catalog = catalog;
        this.exposures = exposures;
        this.audio = audio;
        this.spawns = new SpawnObservationTracker(clock);
        this.observer = observer;
    }

    private boolean eligible(Player player, Level level) {
        return level.isClientSide() && player != null && player.isLocalPlayer() && !player.isSpectator()
                && Minecraft.getInstance().gui.screen() == null;
    }

    private void observeLevel(Level level) {
        if (observedLevel != level) {
            reset();
            observedLevel = level;
        }
    }

    @Override
    public InteractionResult interact(Player player, Level level, InteractionHand hand, BlockHitResult hit) {
        if (!eligible(player, level)) {
            return InteractionResult.PASS;
        }
        observeLevel(level);
        UseOnContext context = new UseOnContext(player, hand, hit);
        ItemStack stack = context.getItemInHand();
        if (stack.getItem() instanceof BlockItem blockItem) {
            // A click is only a candidate: opening a container leaves the placement position unchanged.
            BlockPlaceContext placement = blockItem.updatePlacementContext(new BlockPlaceContext(context));
            if (placement != null && placement.canPlace() && level.isInWorldBounds(placement.getClickedPos())) {
                BlockPos position = placement.getClickedPos();
                placements.expect(position, level.getBlockState(position), stack.getItem());
            }
        } else if (stack.getItem() instanceof SpawnEggItem
                && !(level.getBlockEntity(context.getClickedPos()) instanceof Spawner)) {
            BlockPos clicked = context.getClickedPos();
            BlockPos position = level.getBlockState(clicked).getCollisionShape(level, clicked).isEmpty()
                    ? clicked : clicked.relative(context.getClickedFace());
            expectSpawn(stack, Vec3.atBottomCenterOf(position));
        }
        return InteractionResult.PASS;
    }

    @Override
    public InteractionResult interact(Player player, Level level, InteractionHand hand) {
        if (!eligible(player, level) || !(player.getItemInHand(hand).getItem() instanceof SpawnEggItem)) {
            return InteractionResult.PASS;
        }
        observeLevel(level);
        // Spawn eggs can also be used directly on source water; raycast only during this intentional use.
        Vec3 eye = player.getEyePosition();
        var hit = level.clip(new ClipContext(eye,
                eye.add(player.getViewVector(1.0F).scale(player.blockInteractionRange())),
                ClipContext.Block.OUTLINE, ClipContext.Fluid.SOURCE_ONLY, player));
        if (hit.getType() == HitResult.Type.BLOCK
                && level.getBlockState(hit.getBlockPos()).getBlock() instanceof LiquidBlock) {
            expectSpawn(player.getItemInHand(hand), Vec3.atBottomCenterOf(hit.getBlockPos()));
        }
        return InteractionResult.PASS;
    }

    @Override
    public InteractionResult interact(Player player, Level level, InteractionHand hand,
                                      Entity target, EntityHitResult hitResult) {
        if (!eligible(player, level) || target == null || target instanceof Player) {
            return InteractionResult.PASS;
        }
        observeLevel(level);
        ItemStack stack = player.getItemInHand(hand);
        if (stack.getItem() instanceof SpawnEggItem) {
            // Eggs used on a matching adult can create offspring; await the new entity.
            if (SpawnEggItem.spawnsEntity(stack, target.getType())) {
                expectSpawn(stack, target.position());
            }
        } else {
            // Names the intentionally used animal, without asserting that feeding/taming succeeded.
            expose(TriggerType.USE_ENTITY, BuiltInRegistries.ENTITY_TYPE.getKey(target.getType()));
        }
        return InteractionResult.PASS;
    }

    private void expectSpawn(ItemStack stack, Vec3 position) {
        var type = SpawnEggItem.getType(stack);
        if (type != null) {
            Identifier id = BuiltInRegistries.ENTITY_TYPE.getKey(type);
            spawns.expect(id, position);
        }
    }

    @Override
    public void onLoad(Entity entity, ClientLevel level) {
        if (!eligible(Minecraft.getInstance().player, level)) {
            reset();
            return;
        }
        observeLevel(level);
        spawns.observe(BuiltInRegistries.ENTITY_TYPE.getKey(entity.getType()), entity.position())
                .ifPresent(id -> expose(TriggerType.SPAWN_ENTITY, id));
    }

    @Override
    public void onEndTick(Minecraft client) {
        if (client.level == null || !eligible(client.player, client.level)) {
            reset();
            return;
        }
        observeLevel(client.level);
        placements.drain(client.level::getBlockState)
                .forEach(state -> expose(TriggerType.PLACE_BLOCK, BuiltInRegistries.BLOCK.getKey(state.getBlock())));
        spawns.expire();
    }

    private void expose(TriggerType type, Identifier id) {
        observer.accept(type, id);
        catalog.get().lookup(type, id).ifPresent(concept -> {
            if (exposures.tryExpose(concept)) {
                audio.play(concept);
            }
        });
    }

    public void reset() {
        placements.reset();
        spawns.reset();
        observedLevel = null;
    }
}
