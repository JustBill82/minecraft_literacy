package com.bill.minecraftliteracy.core;

public enum TriggerType {
    ATTACK_BLOCK("attack_block"),
    PLACE_BLOCK("place_block"),
    ATTACK_ENTITY("attack_entity"),
    SPAWN_ENTITY("spawn_entity"),
    USE_ENTITY("use_entity"),
    HELD_ITEM("held_item");

    private final String serializedName;

    TriggerType(String serializedName) {
        this.serializedName = serializedName;
    }

    public String serializedName() {
        return serializedName;
    }

    public static TriggerType fromSerializedName(String value) {
        for (TriggerType type : values()) {
            if (type.serializedName.equals(value)) {
                return type;
            }
        }
        throw new VocabularyFormatException("Unsupported trigger type: " + value);
    }
}
