/* Adapted from PAL's EventLog.java, Copyright (c) 2025 gigachadfr, MIT.
 * See META-INF/licenses/PAL-MIT.txt and docs/TELEMETRY.md. */
package com.bill.minecraftliteracy.logging;

import com.google.gson.Gson;
import com.google.gson.JsonObject;
import org.slf4j.Logger;

import java.io.BufferedWriter;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.time.Instant;
import java.util.UUID;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicLong;

/** PAL JSONL envelope, adapted for retained sessions and bounded background disk writes. */
public final class EventLog implements AutoCloseable {
    private static final Gson GSON = new Gson();
    private static final long ROTATE_BYTES = 16 * 1024 * 1024;
    private final Path directory;
    private final Logger logger;
    private Session session;

    public EventLog(Path directory, Logger logger) {
        this.directory = directory;
        this.logger = logger;
    }

    public synchronized void start(JsonObject metadata) {
        close();
        session = new Session();
        session.worker.start();
        log("session_start", "Gameplay recording started.", metadata);
    }

    public synchronized void log(String type, String message, JsonObject data) {
        if (session == null || !session.running) {
            return;
        }
        String line = session.envelope(type, message, data);
        if (!session.queue.offer(line)) {
            session.dropped.incrementAndGet();
        }
    }

    @Override
    public synchronized void close() {
        if (session == null) {
            return;
        }
        log("session_end", "Gameplay recording ended.", null);
        Session closing = session;
        session = null;
        closing.running = false;
        try {
            closing.worker.join(2_000);
        } catch (InterruptedException exception) {
            Thread.currentThread().interrupt();
        }
    }

    private final class Session {
        private final String id = Instant.now().toString().replace(':', '-') + "-" + UUID.randomUUID();
        private final long started = System.nanoTime();
        private final AtomicLong sequence = new AtomicLong();
        private final AtomicLong dropped = new AtomicLong();
        private final ArrayBlockingQueue<String> queue = new ArrayBlockingQueue<>(4_096);
        private final Thread worker = Thread.ofPlatform().daemon().name("literacy-pal-writer").unstarted(this::write);
        private volatile boolean running = true;

        private String envelope(String type, String message, JsonObject data) {
            JsonObject event = new JsonObject();
            event.addProperty("schema_version", 1);
            event.addProperty("session_id", id);
            event.addProperty("seq", sequence.incrementAndGet());
            event.addProperty("t", Instant.now().toString());
            event.addProperty("elapsed_ms", (System.nanoTime() - started) / 1_000_000);
            event.addProperty("lvl", "INFO");
            event.addProperty("type", type);
            event.addProperty("msg", message);
            if (data != null && !data.isEmpty()) {
                event.add("data", data);
            }
            return GSON.toJson(event); // Serialize the snapshot on the caller thread, never Minecraft objects.
        }

        private BufferedWriter open(int part) throws IOException {
            return Files.newBufferedWriter(directory.resolve("session-" + id + "-" + part + ".jsonl"),
                    StandardCharsets.UTF_8, StandardOpenOption.CREATE_NEW, StandardOpenOption.WRITE);
        }

        private void write() {
            BufferedWriter writer = null;
            try {
                Files.createDirectories(directory);
                int part = 1;
                long bytes = 0;
                long flushedAt = System.nanoTime();
                writer = open(part);
                while (running || !queue.isEmpty()) {
                    String line = queue.poll(200, TimeUnit.MILLISECONDS);
                    if (line != null) {
                        writer.write(line);
                        writer.newLine();
                        bytes += line.getBytes(StandardCharsets.UTF_8).length + 1;
                    }
                    if (System.nanoTime() - flushedAt >= 1_000_000_000L) {
                        writer.flush();
                        flushedAt = System.nanoTime();
                    }
                    if (bytes >= ROTATE_BYTES) {
                        writer.close();
                        writer = open(++part);
                        bytes = 0;
                    }
                }
                long lost = dropped.get();
                if (lost != 0) {
                    JsonObject data = new JsonObject();
                    data.addProperty("count", lost);
                    writer.write(envelope("log_dropped", "Writer queue was full; some events were lost.", data));
                    writer.newLine();
                    logger.warn("Literacy action logging dropped {} events because its queue was full", lost);
                }
            } catch (IOException | InterruptedException exception) {
                logger.warn("Literacy action logging stopped for this session; gameplay and speech continue", exception);
            } finally {
                running = false;
                queue.clear();
                if (writer != null) {
                    try {
                        writer.close();
                    } catch (IOException exception) {
                        logger.warn("Could not close literacy action log", exception);
                    }
                }
            }
        }
    }
}
