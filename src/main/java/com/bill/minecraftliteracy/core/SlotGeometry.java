package com.bill.minecraftliteracy.core;

/** Hit-testing for container slots, which vanilla keeps private. */
public final class SlotGeometry {
    public static final int CREATIVE_WIDTH = 195;
    public static final int CREATIVE_HEIGHT = 136;
    private static final int SLOT_SIZE = 16;

    private SlotGeometry() {
    }

    public static int left(int screenWidth, int imageWidth) {
        return (screenWidth - imageWidth) / 2;
    }

    public static int top(int screenHeight, int imageHeight) {
        return (screenHeight - imageHeight) / 2;
    }

    /** True when the mouse is over a slot at (slotX, slotY) relative to the container's corner. */
    public static boolean contains(int left, int top, int slotX, int slotY, double mouseX, double mouseY) {
        double x = mouseX - left;
        double y = mouseY - top;
        return x >= slotX - 1 && x < slotX + SLOT_SIZE + 1 && y >= slotY - 1 && y < slotY + SLOT_SIZE + 1;
    }
}
