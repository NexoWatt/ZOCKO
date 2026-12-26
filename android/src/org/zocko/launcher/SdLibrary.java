package org.zocko.launcher;

import android.content.ContentResolver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.database.Cursor;
import android.net.Uri;
import android.os.CancellationSignal;
import android.os.OperationCanceledException;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Document;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.nio.charset.StandardCharsets;
import java.util.ArrayDeque;
import java.util.HashSet;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.Timer;
import java.util.TimerTask;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicBoolean;

/** One user-selected SAF tree. Its index is separate from individual file grants. */
final class SdLibrary {
    private static final String TREE = "tree";
    private static final int READ = Intent.FLAG_GRANT_READ_URI_PERMISSION;
    private static final int MAX_GAMES = 2000, MAX_ROWS = 20000, MAX_DIRS = 512, MAX_DEPTH = 4;
    private static final AtomicBoolean scanning = new AtomicBoolean();
    private static final String[] PROJECTION = {
            Document.COLUMN_DOCUMENT_ID, Document.COLUMN_DISPLAY_NAME, Document.COLUMN_MIME_TYPE
    };

    private final GameLibrary library;
    private final SharedPreferences index;
    private final ContentResolver resolver;

    SdLibrary(Context context, GameLibrary games) {
        library = games;
        index = context.getSharedPreferences("sd-index", Context.MODE_PRIVATE);
        resolver = context.getContentResolver();
    }

    boolean busy() { return scanning.get(); }
    boolean connected() { return index.getString(TREE, null) != null; }
    boolean begin() { return scanning.compareAndSet(false, true); }

    /** Return the status and the rows from the same immutable snapshot during scans. */
    JSONObject append(JSONArray games, Set<String> readable) throws JSONException {
        Map<String, ?> snapshot = index.getAll();
        boolean selected = snapshot.get(TREE) instanceof String;
        int start = games.length();
        if (selected) {
            boolean available = readable.contains((String) snapshot.get(TREE));
            for (Map.Entry<String, ?> item : snapshot.entrySet()) {
                if (!item.getKey().startsWith("rom:")) continue;
                JSONObject data = GameLibrary.entry(item.getValue());
                if (data == null || !library.supports(data.optString("system"))) continue;
                games.put(new JSONObject().put("id", item.getKey()).put("source", "sd")
                        .put("name", data.getString("name")).put("system", data.getString("system"))
                        .put("ext", data.optString("ext"))
                        .put("internal", data.optBoolean("internal")).put("available", available));
            }
        }
        return new JSONObject().put("connected", selected).put("busy", busy())
                .put("count", games.length() - start);
    }

    // Only the tree and the document ID stored during the scan can supply a launch URI.
    // The intent grants access to this one child, never to the tree or to its siblings.
    JSONObject resolve(String id, Set<String> readable) {
        Map<String, ?> snapshot = index.getAll();
        Object root = snapshot.get(TREE);
        if (!(root instanceof String) || !readable.contains(root)) return null;
        JSONObject data = GameLibrary.entry(snapshot.get(id));
        if (data == null) return null;
        Uri uri = DocumentsContract.buildDocumentUriUsingTree(Uri.parse((String) root), data.optString("doc"));
        try {
            return data.put("uri", uri.toString());
        } catch (JSONException invalid) {
            return null;
        }
    }

    private void release(String root) {
        if (root == null) return;
        try { resolver.releasePersistableUriPermission(Uri.parse(root), READ); }
        catch (SecurityException ignored) { /* Authority already revoked the grant. */ }
    }

    /** Runs on a worker, never on the UI or the JavaScript bridge thread. */
    String update(String action, Uri selected) {
        try {
            String previous = index.getString(TREE, null);
            if ("disconnect".equals(action)) {
                if (!index.edit().clear().commit()) return "Ordner konnte nicht getrennt werden.";
                release(previous);
                return "Ordner getrennt. Alle Dateien bleiben erhalten.";
            }
            boolean fresh = "pick".equals(action);
            if (!fresh && (!"rescan".equals(action) || previous == null)) return "Wähle zuerst den ROMs-Ordner.";
            Uri tree = fresh ? selected : Uri.parse(previous);
            if (tree == null || !ContentResolver.SCHEME_CONTENT.equals(tree.getScheme())
                    || !DocumentsContract.isTreeUri(tree) || tree.getPathSegments().size() != 2) {
                return "Wähle den Ordner ROMs mit den Systemordnern.";
            }
            if (!fresh && !library.grants().contains(previous)) return "Leserecht fehlt. Bitte Ordner neu wählen.";
            // Scanning only reads metadata, using the temporary grant offered by the picker.
            // Replace the previous index and persist the new grant only after a successful scan.
            SharedPreferences.Editor next = index.edit().clear().putString(TREE, tree.toString());
            Scan scan = new Scan(tree, next);
            scan.run();
            if (fresh) resolver.takePersistableUriPermission(tree, READ);
            if (!next.commit()) {
                if (fresh && !tree.toString().equals(previous)) release(tree.toString());
                return "Index konnte nicht gespeichert werden.";
            }
            if (!tree.toString().equals(previous)) release(previous);
            if (scan.limited) return scan.count + " Spiele · Suchgrenze erreicht.";
            if (scan.count == 0) return "Keine Spiele gefunden. Prüfe Unterordner wie PS1, PS2 oder N64.";
            return scan.count + (scan.count == 1 ? " Spiel" : " Spiele") + " im Ordner.";
        } catch (OperationCanceledException timeout) {
            return "Zeitlimit erreicht. Bitte Ordner erneut einlesen.";
        } catch (RuntimeException | JSONException unavailable) {
            return "Ordner nicht lesbar. Prüfe die SD-Karte oder wähle den Ordner erneut.";
        } finally {
            scanning.set(false);
        }
    }

    private String systemId(String name) {
        String key = name.trim().toLowerCase(Locale.ROOT);
        switch (key) {
            case "ps1": case "playstation": key = "psx"; break;
            case "playstation 2": key = "ps2"; break;
            case "nintendo 64": key = "n64"; break;
            case "chip-8": key = "chip8"; break;
            case "super-chip": key = "schip"; break;
            default: break;
        }
        return library.supports(key) ? key : null;
    }

    private static final class Folder {
        final String doc, system;
        final int depth;
        Folder(String doc, String system, int depth) {
            this.doc = doc;
            this.system = system;
            this.depth = depth;
        }
    }

    private final class Scan {
        final Uri tree;
        final SharedPreferences.Editor next;
        final CancellationSignal signal = new CancellationSignal();
        final ArrayDeque<Folder> pending = new ArrayDeque<>();
        final Set<String> folders = new HashSet<>(), games = new HashSet<>();
        int count, rows;
        boolean limited;

        Scan(Uri tree, SharedPreferences.Editor next) {
            this.tree = tree;
            this.next = next;
        }

        void run() throws JSONException {
            String top = DocumentsContract.getTreeDocumentId(tree);
            folders.add(top);
            pending.add(new Folder(top, null, -1));
            Timer timer = new Timer("ZockoScanTimeout", true);
            timer.schedule(new TimerTask() {
                @Override public void run() { signal.cancel(); }
            }, 45000L);
            try {
                while (!pending.isEmpty()) {
                    signal.throwIfCanceled();
                    if (!scan(pending.remove())) {
                        limited = true;
                        break;
                    }
                }
                signal.throwIfCanceled();
            } finally {
                timer.cancel();
            }
        }

        boolean scan(Folder parent) throws JSONException {
            Uri children = DocumentsContract.buildChildDocumentsUriUsingTree(tree, parent.doc);
            try (Cursor cursor = resolver.query(children, PROJECTION, null, null, null, signal)) {
                if (cursor == null || cursor.getExtras().getBoolean(DocumentsContract.EXTRA_LOADING)
                        || cursor.getExtras().containsKey(DocumentsContract.EXTRA_ERROR)) {
                    throw new IllegalStateException("Incomplete document list");
                }
                int docIndex = cursor.getColumnIndexOrThrow(Document.COLUMN_DOCUMENT_ID);
                int nameIndex = cursor.getColumnIndexOrThrow(Document.COLUMN_DISPLAY_NAME);
                int mimeIndex = cursor.getColumnIndexOrThrow(Document.COLUMN_MIME_TYPE);
                while (cursor.moveToNext()) {
                    signal.throwIfCanceled();
                    if (++rows > MAX_ROWS) return false;
                    String doc = cursor.getString(docIndex), name = cursor.getString(nameIndex);
                    if (doc == null || doc.isEmpty() || doc.length() > 2048 || name == null
                            || name.isEmpty() || name.startsWith(".") || name.length() > 512) continue;
                    if (Document.MIME_TYPE_DIR.equals(cursor.getString(mimeIndex))) {
                        String system = parent.system == null ? systemId(name) : parent.system;
                        if (system == null || folders.contains(doc)) continue;
                        if (parent.depth >= MAX_DEPTH || folders.size() >= MAX_DIRS) {
                            limited = true;
                            continue;
                        }
                        folders.add(doc);
                        pending.add(new Folder(doc, system, parent.depth + 1));
                    } else if (parent.system != null) {
                        String title = library.title(name, parent.system, null);
                        if (title == null || !games.add(doc)) continue;
                        if (count >= MAX_GAMES) return false;
                        // Stable, opaque IDs preserve favorites when the folder is rescanned.
                        String key = tree.toString() + "\n" + parent.system + "\n" + doc;
                        String id = "rom:" + UUID.nameUUIDFromBytes(key.getBytes(StandardCharsets.UTF_8));
                        JSONObject data = new JSONObject().put("doc", doc).put("name", title)
                                .put("system", parent.system)
                                .put("ext", GameLibrary.extension(name))
                                .put("internal", GameLibrary.internal(parent.system, name));
                        next.putString(id, data.toString());
                        count++;
                    }
                }
                return true;
            }
        }
    }
}
