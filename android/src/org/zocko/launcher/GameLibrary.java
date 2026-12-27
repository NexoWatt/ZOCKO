package org.zocko.launcher;

import android.content.ContentResolver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.UriPermission;
import android.content.res.AssetFileDescriptor;
import android.database.Cursor;
import android.net.Uri;
import android.os.CancellationSignal;
import android.provider.DocumentsContract;
import android.provider.OpenableColumns;
import android.util.Base64;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.concurrent.atomic.AtomicBoolean;

/** The native side owns the URI grants. The launcher sees a title, system and opaque ID. */
final class GameLibrary {
    private static final int READ = Intent.FLAG_GRANT_READ_URI_PERMISSION;
    private static final Object LOCK = new Object();
    private static final int CARTRIDGE_LIMIT = 4 * 1024 * 1024;
    private static final AtomicBoolean reading = new AtomicBoolean();
    final SdLibrary sd;
    private final Context context;
    private final SharedPreferences preferences;
    private final ContentResolver resolver;
    private final Map<String, JSONObject> apps = new HashMap<>();
    private final Map<String, JSONObject> systems = new HashMap<>();
    private final Set<String> extensions = new HashSet<>();

    GameLibrary(Context owner) throws IOException, JSONException {
        context = owner.getApplicationContext();
        resolver = context.getContentResolver();
        sd = new SdLibrary(context, this);
        preferences = context.getSharedPreferences("library", Context.MODE_PRIVATE);
        try (InputStream input = context.getAssets().open("catalog.json");
             ByteArrayOutputStream bytes = new ByteArrayOutputStream()) {
            byte[] buf = new byte[8192];
            int len;
            while ((len = input.read(buf)) != -1) bytes.write(buf, 0, len);
            JSONObject catalog = new JSONObject(new String(bytes.toByteArray(), StandardCharsets.UTF_8));
            index(catalog.getJSONArray("apps"), apps);
            index(catalog.getJSONArray("systems"), systems);
        }
        extensions.add("zsave"); // Accept save backups only via the temporary file picker.
        for (JSONObject system : systems.values()) {
            JSONArray ext = system.getJSONArray("ext");
            for (int i = 0; i < ext.length(); i++) extensions.add(ext.getString(i));
        }
    }

    private static void index(JSONArray rows, Map<String, JSONObject> target) throws JSONException {
        for (int i = 0; i < rows.length(); i++) {
            JSONObject row = rows.getJSONObject(i);
            target.put(row.getString("id"), row);
        }
    }

    private static boolean contains(JSONArray array, String item) {
        if (array == null || item == null) return false;
        for (int i = 0; i < array.length(); i++) if (item.equals(array.optString(i))) return true;
        return false;
    }

    JSONObject app(String id) { return apps.get(id); }
    boolean supports(String id) { return systems.containsKey(id); }

    static JSONObject entry(Object encoded) {
        if (encoded instanceof String) {
            try { return new JSONObject((String) encoded); }
            catch (JSONException ignored) { }
        }
        return null;
    }

    Set<String> grants() {
        Set<String> result = new HashSet<>();
        for (UriPermission grant : resolver.getPersistedUriPermissions()) {
            if (grant.isReadPermission()) result.add(grant.getUri().toString());
        }
        return result;
    }

    JSONArray games(Set<String> readable) {
        JSONArray result = new JSONArray();
        for (Map.Entry<String, ?> pair : preferences.getAll().entrySet()) {
            JSONObject data = entry(pair.getValue());
            if (data == null || !supports(data.optString("system"))) continue;
            try {
                result.put(new JSONObject().put("id", pair.getKey()).put("name", data.getString("name"))
                        .put("system", data.getString("system"))
                        .put("ext", data.optString("ext"))
                        .put("internal", data.optBoolean("internal"))
                        .put("available", readable.contains(data.getString("uri"))));
            } catch (JSONException ignored) { }
        }
        return result;
    }

    // Only the result of the system document picker reaches this method. Do not trust
    // display names or infer filesystem paths from provider-specific document IDs.
    private String checkedName(Uri uri, String systemId, Set<String> accept) {
        return checkedName(uri, systemId, accept, null);
    }

    private String checkedName(Uri uri, String systemId, Set<String> accept, CancellationSignal signal) {
        String name = displayName(uri, signal);
        return title(name, systemId, accept) == null ? null : name;
    }

    String displayName(Uri uri, CancellationSignal signal) {
        if (uri == null || !ContentResolver.SCHEME_CONTENT.equals(uri.getScheme())
                || !DocumentsContract.isDocumentUri(context, uri)) return null;
        try (Cursor cursor = resolver.query(uri, new String[]{OpenableColumns.DISPLAY_NAME},
                null, null, null, signal)) {
            if (cursor == null || !cursor.moveToFirst()) return null;
            return cursor.getString(0);
        }
    }

    static String extension(String name) {
        return name.substring(name.lastIndexOf('.') + 1).toLowerCase(Locale.ROOT);
    }

    private static String internalExtension(String system) {
        if ("nes".equals(system) || "gb".equals(system) || "gba".equals(system)
                || "gbc".equals(system) || "sms".equals(system)) return system;
        if ("gamegear".equals(system)) return "gg";
        if ("sg1000".equals(system)) return "sg";
        if ("chip8".equals(system)) return "ch8";
        if ("schip".equals(system)) return "sc8";
        return null;
    }

    private static int cartLimit(String extension) {
        switch (extension) {
            case "ch8":
            case "sc8": return 3584;
            case "gba": return 32 << 20;
            case "gbc": return 8 << 20;
            case "sms":
            case "gg": return 1 << 20;
            case "sg": return 64 << 10;
            default: return CARTRIDGE_LIMIT;
        }
    }

    static boolean internal(String system, String name) {
        String ext = internalExtension(system);
        return ext != null && ext.equals(extension(name));
    }

    String title(String name, String systemId, Set<String> accept) {
        if (name == null || name.length() > 512 || name.indexOf('/') >= 0
                || name.indexOf('\\') >= 0) return null;
        int dot = name.lastIndexOf('.');
        if (dot <= 0) return null;
        String ext = extension(name);
        if (systemId != null) {
            JSONObject system = systems.get(systemId);
            if (system == null || !contains(system.optJSONArray("ext"), ext)) return null;
        } else if (!extensions.contains(ext) || (!accept.isEmpty() && !accept.contains(ext))) {
            return null;
        }
        String title = name.substring(0, dot).replaceAll("[\\p{Cc}\\p{Cf}]", "").trim();
        return title.isEmpty() ? null : title;
    }

    /** Temporary file input for the bundled player. No permanent grant or library entry. */
    Uri[] forPlayer(Set<Uri> uris, String[] types, boolean multiple) {
        Set<String> images = CoverFiles.requested(types);
        if (!images.isEmpty()) {
            // Only a user-selected image. Never persist its URI or add it as a game.
            if (uris.size() != 1) return null;
            Uri uri = uris.iterator().next();
            try {
                CancellationSignal signal = new CancellationSignal();
                String type = CoverFiles.imageType(displayName(uri, signal));
                return type != null && images.contains(type)
                        && type.equals(RomCover.read(resolver, uri, type, signal, true))
                        ? new Uri[]{uri} : null;
            } catch (IOException | RuntimeException ignored) {
                return null;
            }
        }
        Set<String> accept = new HashSet<>();
        if (types != null) {
            for (String type : types) {
                if (type == null) continue;
                for (String suffix : type.split(",")) {
                    String token = suffix.trim().toLowerCase(Locale.ROOT);
                    if (token.startsWith(".")) accept.add(token.substring(1));
                }
            }
        }
        List<Uri> valid = new ArrayList<>();
        for (Uri uri : uris) {
            try {
                if (checkedName(uri, null, accept) != null) {
                    valid.add(uri);
                    if (!multiple) break;
                }
            } catch (RuntimeException ignored) { }
        }
        return valid.isEmpty() ? null : valid.toArray(new Uri[0]);
    }

    /** Only explicit SAF selections with persistent read access enter the external library. */
    String remember(Set<Uri> uris, String systemId) {
        Map<Uri, String> candidates = new LinkedHashMap<>();
        for (Uri uri : uris) {
            try {
                String name = checkedName(uri, systemId, null);
                if (name != null) candidates.put(uri, name);
            } catch (RuntimeException ignored) { /* Skip inaccessible documents. */ }
        }
        int added = 0, duplicates = 0;
        synchronized (LOCK) {
            Set<String> existing = new HashSet<>();
            for (Object value : preferences.getAll().values()) {
                JSONObject prior = entry(value);
                if (prior != null && systemId.equals(prior.optString("system"))) {
                    existing.add(prior.optString("uri"));
                }
            }
            SharedPreferences.Editor batch = preferences.edit();
            for (Map.Entry<Uri, String> candidate : candidates.entrySet()) {
                Uri uri = candidate.getKey();
                try {
                    // Renew a lost grant even when the file is already indexed.
                    resolver.takePersistableUriPermission(uri, READ);
                    if (existing.contains(uri.toString())) {
                        duplicates++;
                        continue;
                    }
                    String id = "rom:" + UUID.randomUUID();
                    String name = candidate.getValue();
                    JSONObject data = new JSONObject().put("uri", uri.toString())
                            .put("name", title(name, systemId, null)).put("system", systemId)
                            .put("ext", extension(name)).put("internal", internal(systemId, name));
                    batch.putString(id, data.toString());
                    added++;
                } catch (RuntimeException | JSONException ignored) { /* No persistent grant. */ }
            }
            batch.apply();
        }
        int skipped = uris.size() - added - duplicates;
        return added + " hinzugefügt" + (duplicates > 0 ? " · " + duplicates + " bereits vorhanden" : "")
                + (skipped > 0 ? " · " + skipped + " ohne Leserecht oder falsches Format" : "");
    }

    boolean forget(String id) {
        if (id == null || !id.startsWith("rom:")) return false;
        synchronized (LOCK) {
            JSONObject data = entry(preferences.getString(id, null));
            if (data == null) return false;
            preferences.edit().remove(id).apply();
            String uri = data.optString("uri");
            for (Object value : preferences.getAll().values()) {
                JSONObject prior = entry(value);
                if (prior != null && uri.equals(prior.optString("uri"))) return true;
            }
            try { resolver.releasePersistableUriPermission(Uri.parse(uri), READ); }
            catch (RuntimeException ignored) { /* May have been revoked by the provider. */ }
            return true;
        }
    }

    JSONObject resolve(String id) {
        if (id == null || !id.startsWith("rom:") || id.length() > 80) return null;
        Set<String> readable = grants();
        JSONObject data = entry(preferences.getString(id, null));
        if (data == null) return sd.resolve(id, readable);
        return readable.contains(data.optString("uri")) ? data : null;
    }

    // Only the integrated engines can fetch bytes. Never accept a path or a URI from JS.
    private String readCart(String id, CancellationSignal signal) throws IOException {
        JSONObject data = resolve(id);
        if (data == null) return "";
        String system = data.optString("system");
        String ext = internalExtension(system);
        if (ext == null) return "";
        int limit = cartLimit(ext);
        Uri uri = Uri.parse(data.optString("uri"));
        // NES also permits external .unf/.unif files. The built-in core accepts only .nes.
        if (checkedName(uri, null, Collections.singleton(ext), signal) == null) return "";
        signal.throwIfCanceled();
        try (AssetFileDescriptor fd = resolver.openAssetFileDescriptor(uri, "r", signal)) {
            if (fd == null) return "";
            long length = fd.getLength();
            if (length == 0 || length > limit) return "";
            try (InputStream input = fd.createInputStream()) {
                // Bound even providers of unknown length. Reject trailing bytes
                // instead of passing truncated cartridges to the WebView.
                byte[] bytes = new byte[length < 0 ? limit : (int) length];
                int size = 0;
                while (size < bytes.length) {
                    signal.throwIfCanceled();
                    int n = input.read(bytes, size, Math.min(16384, bytes.length - size));
                    if (n < 0) break;
                    if (n == 0) return "";
                    size += n;
                }
                if (size == 0 || (size == bytes.length && input.read() != -1)) return "";
                return Base64.encodeToString(bytes, 0, size, Base64.NO_WRAP);
            }
        }
    }

    String cart(String id) {
        if (id == null || !id.startsWith("rom:") || id.length() > 80
                || !reading.compareAndSet(false, true)) return "";
        CancellationSignal signal = new CancellationSignal();
        FutureTask<String> job = new FutureTask<>(() -> readCart(id, signal));
        new Thread(() -> {
            try { job.run(); }
            finally { reading.set(false); }
        }, "ZockoCartridge").start();
        try {
            return job.get(4, TimeUnit.SECONDS);
        } catch (ExecutionException unavailable) {
            return "";
        } catch (InterruptedException | TimeoutException slow) {
            if (slow instanceof InterruptedException) Thread.currentThread().interrupt();
            job.cancel(true);
            // Binder cancellation must not block the JavaScript bridge either.
            new Thread(signal::cancel, "ZockoCancel").start();
            return "";
        }
    }
}
