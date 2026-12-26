package org.zocko.launcher;

import android.content.ContentResolver;
import android.content.ContentValues;
import android.database.Cursor;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.provider.MediaStore;
import android.provider.OpenableColumns;
import android.webkit.MimeTypeMap;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.lang.ref.WeakReference;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.UUID;

/**
 * Stages a user-selected, flat EXE/BIN installer set for Winlator's default D:.
 * No installer is executed. Copies in shared Downloads survive uninstall.
 * Keep ZOCKO open while copying. Pending items expire via MediaStore if Android
 * kills this process. No long-lived grants, persistent history or background job.
 */
final class PcFiles {
    private static final long LIMIT = 128L << 30, RESERVE = 256L << 20;
    private static final int MAX_FILES = 128;
    private static boolean busy;
    private static volatile boolean cancelled;
    private static String message = "", folder = "";
    private static int percent;

    private PcFiles() {}

    static synchronized JSONObject status() {
        JSONObject state = new JSONObject();
        try {
            state.put("busy", busy).put("message", message)
                    .put("folder", folder).put("percent", percent);
        } catch (JSONException impossible) { throw new AssertionError(impossible); }
        return state;
    }

    static synchronized boolean cancel() {
        if (!busy || cancelled) return false;
        cancelled = true;
        message = "Kopie wird abgebrochen …";
        return true;
    }

    static synchronized void copy(MainActivity host, Set<Uri> uris) {
        if (busy) {
            host.pcFilesDone("Eine Kopie läuft bereits.");
            return;
        }
        folder = "";
        percent = 0;
        if (Build.VERSION.SDK_INT < 29 || uris == null || uris.isEmpty() || uris.size() > MAX_FILES) {
            message = Build.VERSION.SDK_INT < 29
                    ? "Vor Android 10 bitte die Dateien selbst in Downloads ablegen."
                    : "Wähle eine EXE und bis zu 127 zugehörige BIN-Dateien.";
            host.pcFilesDone(message);
            return;
        }
        ContentResolver resolver = host.getApplicationContext().getContentResolver();
        WeakReference<MainActivity> target = new WeakReference<>(host);
        List<Uri> selection = new ArrayList<>(uris);
        busy = true;
        cancelled = false;
        message = "Dateien und Speicherplatz werden geprüft …";
        new Thread(() -> stage(resolver, selection, target), "ZockoPcFiles").start();
    }

    private static final class Problem extends IOException {
        Problem(String explanation) { super(explanation); }
    }

    private static void check() throws Problem {
        if (cancelled) throw new Problem("Kopie abgebrochen.");
    }

    private static final class Part {
        final Uri source;
        final String name;
        final long size;
        Uri destination;

        Part(ContentResolver resolver, Uri source) throws IOException {
            if (source == null || !"content".equals(source.getScheme()) || source.getAuthority() == null)
                throw new Problem("Wähle die Dateien über die Android-Dateiauswahl.");
            this.source = source;
            try (Cursor c = resolver.query(source, new String[]{
                    OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE}, null, null, null)) {
                if (c == null || !c.moveToFirst()) throw new IOException();
                name = c.getString(c.getColumnIndexOrThrow(OpenableColumns.DISPLAY_NAME));
                int column = c.getColumnIndex(OpenableColumns.SIZE);
                size = column < 0 || c.isNull(column) ? -1 : c.getLong(column);
                if (c.moveToNext() || !validName(name))
                    throw new Problem("Nur EXE- und BIN-Dateien mit gültigen Windows-Dateinamen auswählen.");
                if (size == 0) throw new Problem("Eine der gewählten Dateien ist leer.");
            }
        }

        boolean exe() { return name.toLowerCase(Locale.ROOT).endsWith(".exe"); }

        void create(ContentResolver resolver, String relative) throws IOException {
            ContentValues fields = new ContentValues();
            fields.put(MediaStore.MediaColumns.DISPLAY_NAME, name);
            fields.put(MediaStore.MediaColumns.RELATIVE_PATH, relative);
            String type = MimeTypeMap.getSingleton().getMimeTypeFromExtension(exe() ? "exe" : "bin");
            fields.put(MediaStore.MediaColumns.MIME_TYPE, type != null ? type : "application/octet-stream");
            fields.put(MediaStore.MediaColumns.IS_PENDING, 1);
            destination = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, fields);
            if (destination == null) throw new IOException();
        }

        void publish(ContentResolver resolver) throws IOException {
            ContentValues fields = new ContentValues();
            fields.put(MediaStore.MediaColumns.IS_PENDING, 0);
            if (resolver.update(destination, fields, null, null) != 1) throw new IOException();
            // An auto-renamed BIN breaks multi-part setups. Fail the complete import.
            try (Cursor c = resolver.query(destination, new String[]{OpenableColumns.DISPLAY_NAME},
                    null, null, null)) {
                if (c == null || !c.moveToFirst() || !name.equals(c.getString(0)))
                    throw new Problem("Android hat Dateinamen geändert. Bitte manuell nach Downloads kopieren.");
            }
        }
    }

    static boolean validName(String name) {
        if (name == null || name.length() > 200 || name.getBytes(StandardCharsets.UTF_8).length > 200
                || !name.equals(name.trim()) || name.startsWith(".") || name.contains("..")
                || !name.matches("[\\p{L}\\p{N}\\p{M} ._(){}+\\[\\]@#&'!,=$~-]+\\.(?i:exe|bin)"))
            return false;
        String stem = name.substring(0, name.indexOf('.')).trim().toUpperCase(Locale.ROOT);
        return !stem.matches("CON|PRN|AUX|NUL|CONIN\\$|CONOUT\\$|(?:COM|LPT)[0-9¹²³]");
    }

    private static long available() {
        return Environment.getExternalStorageDirectory().getUsableSpace() - RESERVE;
    }

    private static synchronized void progress(int value, String label) {
        if (!cancelled) {
            percent = Math.min(99, value);
            message = label;
        }
    }

    private static void stage(ContentResolver resolver, List<Uri> sources, WeakReference<MainActivity> target) {
        List<Part> parts = new ArrayList<>();
        String id = "Setup-" + UUID.randomUUID().toString().substring(0, 8);
        String relative = Environment.DIRECTORY_DOWNLOADS + "/ZOCKO/" + id + "/";
        String result;
        try {
            Set<String> names = new HashSet<>();
            Part installer = null;
            long total = 0;
            boolean known = true;
            for (Uri source : sources) {
                check();
                Part part = new Part(resolver, source);
                if (!names.add(part.name.toUpperCase(Locale.ROOT)))
                    throw new Problem("Mehrere Dateien haben denselben Namen.");
                if (part.exe()) {
                    if (installer != null) throw new Problem("Bitte nur eine Setup-EXE je Kopie wählen.");
                    installer = part;
                } else parts.add(part);
                if (part.size < 0) known = false;
                else if (part.size > LIMIT - total) throw new Problem("Die Auswahl übersteigt 128 GiB.");
                else total += part.size;
            }
            if (installer == null) throw new Problem("Wähle die Setup-EXE zusammen mit ihren BIN-Dateien.");
            parts.add(installer); // Never expose the installer before all its payloads.
            long budget = available();
            if (total > budget) throw new Problem("Nicht genug freier Speicher. 256 MiB bleiben reserviert.");
            long written = 0, nextCheck = 0;
            byte[] buffer = new byte[256 * 1024];
            for (int i = 0; i < parts.size(); i++) {
                Part part = parts.get(i);
                check();
                String label = "Kopiere Datei " + (i + 1) + " von " + parts.size() + " …";
                progress((int)(known ? written * 100 / total : i * 100 / parts.size()), label);
                part.create(resolver, relative);
                long count = 0;
                try (InputStream in = resolver.openInputStream(part.source);
                     OutputStream out = resolver.openOutputStream(part.destination, "w")) {
                    if (in == null || out == null) throw new IOException();
                    while (true) {
                        check();
                        int n = in.read(buffer);
                        if (n < 0) break;
                        if (n == 0 || (part.size >= 0 && count + n > part.size)) throw new IOException();
                        if (part.exe() && count < 2) {
                            for (int k = 0; k < n && count + k < 2; k++) {
                                if (buffer[k] != (count + k == 0 ? 'M' : 'Z'))
                                    throw new Problem("Die EXE hat keinen Windows-Dateikopf.");
                            }
                        }
                        if (written + n > LIMIT) throw new Problem("Die Auswahl übersteigt 128 GiB.");
                        if (written + n > nextCheck) nextCheck = written + Math.min(16L << 20, available());
                        if (written + n > budget || written + n > nextCheck)
                            throw new Problem("Nicht genug freier Speicher für die Kopie.");
                        out.write(buffer, 0, n);
                        written += n;
                        count += n;
                        if (known) progress((int)(written * 100 / total), label);
                    }
                    if (count < (part.exe() ? 64 : 1) || (part.size >= 0 && count != part.size))
                        throw new Problem("Eine Datei ist unvollständig. Bitte Original prüfen.");
                }
            }
            for (Part part : parts) {
                check();
                part.publish(resolver);
            }
            synchronized (PcFiles.class) {
                check();
                folder = "D:\\ZOCKO\\" + id;
                result = "In Winlator den Container starten und die EXE unter " + folder + " öffnen.";
                percent = 100;
                message = result;
                busy = false;
            }
        } catch (IOException | RuntimeException failure) {
            boolean remaining = false;
            for (Part part : parts) {
                if (part.destination == null) continue;
                try {
                    if (resolver.delete(part.destination, null, null) != 1) remaining = true;
                } catch (RuntimeException ignored) { remaining = true; }
            }
            synchronized (PcFiles.class) {
                result = cancelled ? "Kopie abgebrochen." : failure instanceof Problem ? failure.getMessage()
                        : "Kopie fehlgeschlagen. Prüfe Dateizugriff und freien Speicher.";
                if (remaining) result += " Bitte " + relative + " auf Reste prüfen.";
                message = result;
                percent = 0;
                busy = false;
            }
        }
        MainActivity host = target.get();
        if (host != null) {
            String notice = result;
            host.runOnUiThread(() -> {
                if (!host.isFinishing() && !host.isDestroyed()) host.pcFilesDone(notice);
            });
        }
    }
}
