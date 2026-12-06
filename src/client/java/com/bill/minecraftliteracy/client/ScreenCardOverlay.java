package com.bill.minecraftliteracy.client;

import com.bill.minecraftliteracy.core.ExposureManager;
import net.fabricmc.fabric.api.client.screen.v1.ScreenEvents;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.screens.Screen;

/** Draws the card above in-game screens (inventories, chests) so it isn't hidden behind them. */
public final class ScreenCardOverlay implements ScreenEvents.AfterInit {
    private final ExposureManager exposureManager;
    private final CardRenderer card;

    public ScreenCardOverlay(ExposureManager exposureManager, CardRenderer card) {
        this.exposureManager = exposureManager;
        this.card = card;
    }

    @Override
    public void afterInit(Minecraft client, Screen screen, int width, int height) {
        if (client.level == null) {
            return;
        }
        ScreenEvents.afterExtract(screen).register((current, graphics, mouseX, mouseY, delta) ->
                exposureManager.currentExposure().ifPresent(view -> card.render(graphics, view)));
    }
}
