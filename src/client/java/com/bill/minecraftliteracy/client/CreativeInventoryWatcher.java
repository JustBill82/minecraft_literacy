package com.bill.minecraftliteracy.client;

import com.bill.minecraftliteracy.core.Concept;
import com.bill.minecraftliteracy.core.ExposureManager;
import com.bill.minecraftliteracy.core.LiteracyConfig;
import com.bill.minecraftliteracy.core.SearchMatch;
import com.bill.minecraftliteracy.core.SlotGeometry;
import com.bill.minecraftliteracy.core.TriggerType;
import com.bill.minecraftliteracy.core.VocabularyCatalog;
import net.fabricmc.fabric.api.client.screen.v1.ScreenEvents;
import net.fabricmc.fabric.api.client.screen.v1.ScreenKeyboardEvents;
import net.fabricmc.fabric.api.client.screen.v1.ScreenMouseEvents;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.components.EditBox;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.client.gui.screens.inventory.CreativeModeInventoryScreen;
import net.minecraft.client.input.CharacterEvent;
import net.minecraft.client.input.MouseButtonEvent;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
import net.minecraft.world.entity.player.Inventory;
import net.minecraft.world.inventory.Slot;
import net.minecraft.world.item.ItemStack;

import java.util.LinkedHashSet;
import java.util.Optional;
import java.util.Set;
import java.util.function.LongSupplier;
import java.util.function.Supplier;

/**
 * The creative inventory: letters he types into the search box are said aloud, a search that
 * lands on one of his words shows it, and taking a known item from the grid says its word.
 * Observation only; vanilla handles every key and click as usual.
 */
public final class CreativeInventoryWatcher implements ScreenEvents.AfterInit {
    static final long SAME_LETTER_QUIET_MILLIS = 120;
    static final long SEARCH_SETTLE_MILLIS = 600;

    private final Supplier<VocabularyCatalog> catalog;
    private final ExposureManager exposures;
    private final LiteracyAudioPlayer audio;
    private final LiteracyConfig.Features features;
    private final GameplayActionLogger log;
    private final LongSupplier clock;

    public CreativeInventoryWatcher(Supplier<VocabularyCatalog> catalog, ExposureManager exposures,
                                    LiteracyAudioPlayer audio, LiteracyConfig.Features features,
                                    GameplayActionLogger log, LongSupplier clock) {
        this.catalog = catalog;
        this.exposures = exposures;
        this.audio = audio;
        this.features = features;
        this.log = log;
        this.clock = clock;
    }

    @Override
    public void afterInit(Minecraft client, Screen screen, int width, int height) {
        if (!(screen instanceof CreativeModeInventoryScreen creative)) {
            return;
        }
        // Fabric resets a screen's events when it re-initializes, so each init gets a fresh session.
        Session session = new Session(creative, findSearchBox(creative));
        ScreenKeyboardEvents.afterCharType(screen).register((current, event) -> session.typed(event));
        ScreenMouseEvents.beforeMouseClick(screen).register((current, event) -> session.clicked(event));
        ScreenEvents.afterTick(screen).register(current -> session.tick());
    }

    private static EditBox findSearchBox(CreativeModeInventoryScreen screen) {
        return screen.children().stream()
                .filter(EditBox.class::isInstance)
                .map(EditBox.class::cast)
                .findFirst()
                .orElse(null);
    }

    private final class Session {
        private final CreativeModeInventoryScreen screen;
        private final EditBox search;
        private String lastText;
        private long lastChangeAt;
        private boolean settling;
        private String lastFoundId;
        private char lastLetter;
        private long lastLetterAt = Long.MIN_VALUE / 2;

        Session(CreativeModeInventoryScreen screen, EditBox search) {
            this.screen = screen;
            this.search = search;
            this.lastText = search == null ? "" : search.getValue();
        }

        void typed(CharacterEvent event) {
            if (!features.typingLetters() || search == null || !search.isFocused()) {
                return;
            }
            int codepoint = event.codepoint();
            if (codepoint > 127 || !Character.isLetter(codepoint)) {
                return;
            }
            char letter = Character.toUpperCase((char) codepoint);
            long now = clock.getAsLong();
            // Holding a key repeats it quickly; say a repeated letter only after a short pause.
            if (letter != lastLetter || now - lastLetterAt >= SAME_LETTER_QUIET_MILLIS) {
                audio.playLetter(letter);
            }
            lastLetter = letter;
            lastLetterAt = now;
        }

        void tick() {
            if (search == null) {
                return;
            }
            String text = search.getValue();
            long now = clock.getAsLong();
            if (!text.equals(lastText)) {
                lastText = text;
                lastChangeAt = now;
                settling = true;
                return;
            }
            if (settling && now - lastChangeAt >= SEARCH_SETTLE_MILLIS) {
                settling = false;
                log.inventorySearch(text);
                if (features.inventoryWords()) {
                    announceFoundWord(text);
                }
            }
        }

        private void announceFoundWord(String text) {
            Optional<Concept> found = SearchMatch.find(text, visibleConcepts());
            String foundId = found.map(Concept::id).orElse(null);
            if (foundId == null || foundId.equals(lastFoundId)) {
                lastFoundId = foundId;
                return;
            }
            lastFoundId = foundId;
            // Word only: he is mid-typing, so the letters would talk over his own.
            if (exposures.tryExpose(found.get(), true)) {
                audio.play(found.get(), true);
            }
        }

        private Set<Concept> visibleConcepts() {
            Set<Concept> concepts = new LinkedHashSet<>();
            for (Slot slot : screen.getMenu().slots) {
                if (isGridSlot(slot)) {
                    concept(slot.getItem()).ifPresent(concepts::add);
                }
            }
            return concepts;
        }

        void clicked(MouseButtonEvent event) {
            int left = SlotGeometry.left(screen.width, SlotGeometry.CREATIVE_WIDTH);
            int top = SlotGeometry.top(screen.height, SlotGeometry.CREATIVE_HEIGHT);
            for (Slot slot : screen.getMenu().slots) {
                if (isGridSlot(slot) && SlotGeometry.contains(left, top, slot.x, slot.y, event.x(), event.y())) {
                    ItemStack stack = slot.getItem();
                    Optional<Concept> concept = concept(stack);
                    log.inventoryTake(itemId(stack), concept);
                    if (features.inventoryWords() && concept.isPresent() && exposures.tryExpose(concept.get())) {
                        audio.play(concept.get());
                    }
                    return;
                }
            }
        }

        private boolean isGridSlot(Slot slot) {
            return slot.isActive() && !(slot.container instanceof Inventory) && !slot.getItem().isEmpty();
        }

        private Optional<Concept> concept(ItemStack stack) {
            return catalog.get().lookup(TriggerType.HELD_ITEM, itemId(stack));
        }

        private Identifier itemId(ItemStack stack) {
            return BuiltInRegistries.ITEM.getKey(stack.getItem());
        }
    }
}
