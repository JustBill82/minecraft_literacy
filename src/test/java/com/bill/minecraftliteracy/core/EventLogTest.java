package com.bill.minecraftliteracy.core;

import com.bill.minecraftliteracy.logging.EventLog;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.slf4j.LoggerFactory;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

import static org.junit.jupiter.api.Assertions.*;

final class EventLogTest {
    @TempDir Path directory;

    @Test
    void keepsSessionsAndDrainsEventsWithSafeJsonEscaping() throws Exception {
        EventLog log = new EventLog(directory, LoggerFactory.getLogger("test"));
        JsonObject data = new JsonObject();
        data.addProperty("item_id", "test:\"quoted\"\nitem");
        log.start(new JsonObject());
        log.log("hotbar_selected", "Selected.", data);
        data.addProperty("item_id", "mutated");
        log.close();
        log.start(new JsonObject());
        log.close();
        List<Path> paths;
        try (var stream = Files.list(directory)) {
            paths = stream.sorted().toList();
        }
        assertEquals(2, paths.size());
        var first = Files.readAllLines(paths.getFirst());
        assertEquals(3, first.size());
        JsonObject selected = JsonParser.parseString(first.get(1)).getAsJsonObject();
        assertEquals("test:\"quoted\"\nitem", selected.getAsJsonObject("data").get("item_id").getAsString());
        assertEquals(2, selected.get("seq").getAsInt());
        assertEquals("INFO", selected.get("lvl").getAsString());
        assertEquals(1, selected.get("schema_version").getAsInt());
        assertEquals("session_end", JsonParser.parseString(first.getLast()).getAsJsonObject().get("type").getAsString());
        assertNotEquals(selected.get("session_id"), JsonParser.parseString(Files.readAllLines(paths.getLast()).getFirst())
                .getAsJsonObject().get("session_id"));
    }

    @Test
    void loggingOutsideSessionAndUnwritableDestinationDoNotThrow() throws Exception {
        Path file = directory.resolve("not-a-directory");
        Files.writeString(file, "existing");
        EventLog log = new EventLog(file, LoggerFactory.getLogger("test"));
        assertDoesNotThrow(() -> {
            log.log("ignored", "No session.", null);
            log.start(new JsonObject());
            log.log("test", "Cannot write.", null);
            log.close();
            log.close();
        });
        assertEquals("existing", Files.readString(file));
    }
}
