package com.bill.minecraftliteracy.client;

import com.bill.minecraftliteracy.core.ExposureManager;
import net.fabricmc.fabric.api.client.rendering.v1.hud.HudElement;
import net.minecraft.client.DeltaTracker;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiGraphicsExtractor;

import java.util.Objects;

/** The card during play. While a screen is open, {@link ScreenCardOverlay} draws it on top instead. */
public final class LiteracyHud implements HudElement {
    private final ExposureManager exposureManager;
    private final CardRenderer card;

    public LiteracyHud(ExposureManager exposureManager, CardRenderer card) {
        this.exposureManager = Objects.requireNonNull(exposureManager, "exposureManager");
        this.card = Objects.requireNonNull(card, "card");
    }

    @Override
    public void extractRenderState(GuiGraphicsExtractor graphics, DeltaTracker deltaTracker) {
        if (Minecraft.getInstance().gui.screen() != null) {
            return;
        }
        exposureManager.currentExposure().ifPresent(view -> card.render(graphics, view));
    }
}
