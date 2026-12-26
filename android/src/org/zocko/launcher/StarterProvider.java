package org.zocko.launcher;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.Binder;
import android.os.ParcelFileDescriptor;
import android.os.Process;
import android.provider.OpenableColumns;

import java.io.File;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/** Private provider for four bundled titles. Never interprets a caller's path. */
public final class StarterProvider extends ContentProvider {
    private static final String MIME = "application/octet-stream";
    private static final int LIMIT = 2 * 1024 * 1024;
    private static final String[] COLUMNS = {OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE};

    enum Game {
        STERNWACHE("sternwache", "psx"),
        SCHALTWERK("schaltwerk", "psx"),
        FUNKFEUER("funkfeuer", "ps2"),
        BLITZLICHT("blitzlicht", "ps2");

        final String id, system, name;
        final Uri uri;

        Game(String slug, String system) {
            this.id = "pack:" + slug;
            this.system = system;
            name = slug + ("psx".equals(system) ? ".exe" : ".elf");
            uri = Uri.parse("content://org.zocko.launcher.starter/" + name);
        }

        boolean allows(String pkg) {
            if ("ps2".equals(system)) return "com.virtualapplications.play".equals(pkg);
            return "com.github.stenzek.duckstation".equals(pkg)
                    || "com.retroarch".equals(pkg) || "com.retroarch.aarch64".equals(pkg)
                    || "com.retroarch.ra32".equals(pkg);
        }
    }

    static Game find(String id) {
        for (Game game : Game.values()) if (game.id.equals(id)) return game;
        return null;
    }

    private Game granted(Uri uri) {
        for (Game game : Game.values()) {
            if (game.uri.equals(uri) && (Binder.getCallingUid() == Process.myUid()
                    || game.allows(getCallingPackage()))) return game;
        }
        return null;
    }

    @Override public boolean onCreate() { return true; }

    @Override public String getType(Uri uri) {
        return granted(uri) == null ? null : MIME;
    }

    /** Read only the exact archive entry. A metadata query can count bytes without a file. */
    private int unpack(Game game, OutputStream output) throws IOException {
        String path = "ZOCKO/ROMs/" + game.system + "/" + game.name;
        try (ZipInputStream zip = new ZipInputStream(getContext().getAssets().open("starter.zip"))) {
            ZipEntry entry;
            while ((entry = zip.getNextEntry()) != null) {
                if (!path.equals(entry.getName())) continue;
                byte[] buffer = new byte[8192];
                int size = 0, count;
                while ((count = zip.read(buffer)) != -1) {
                    if (count == 0 || count > LIMIT - size) throw new IOException("Invalid size");
                    if (output != null) output.write(buffer, 0, count);
                    size += count;
                }
                if (size > 0) return size;
                break;
            }
        }
        throw new FileNotFoundException(game.name);
    }

    @Override public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        Game game = granted(uri);
        if (game == null || !"r".equals(mode)) throw new FileNotFoundException();
        try {
            File copy = File.createTempFile("starter-", ".tmp", getContext().getCacheDir());
            try {
                try (OutputStream output = new FileOutputStream(copy)) {
                    unpack(game, output);
                }
                return ParcelFileDescriptor.open(copy, ParcelFileDescriptor.MODE_READ_ONLY);
            } finally {
                // Unlink immediately. The emulator keeps a seekable descriptor until close.
                copy.delete();
            }
        } catch (IOException unavailable) {
            throw new FileNotFoundException(game.name);
        }
    }

    @Override public Cursor query(Uri uri, String[] projection, String selection,
                                  String[] args, String order) {
        Game game = granted(uri);
        if (game == null) return null;
        String[] columns = projection != null ? projection : COLUMNS;
        Object[] row = new Object[columns.length];
        try {
            int size = unpack(game, null);
            for (int i = 0; i < columns.length; i++) {
                if (OpenableColumns.DISPLAY_NAME.equals(columns[i])) row[i] = game.name;
                else if (OpenableColumns.SIZE.equals(columns[i])) row[i] = size;
                else if ("mime_type".equals(columns[i])) row[i] = MIME;
            }
        } catch (IOException unavailable) {
            return null;
        }
        MatrixCursor result = new MatrixCursor(columns, 1);
        result.addRow(row);
        return result;
    }

    @Override public Uri insert(Uri uri, ContentValues values) {
        throw new UnsupportedOperationException();
    }

    @Override public int update(Uri uri, ContentValues values, String selection, String[] args) {
        throw new UnsupportedOperationException();
    }

    @Override public int delete(Uri uri, String selection, String[] args) {
        throw new UnsupportedOperationException();
    }
}
