package org.zocko.launcher;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.ProgressDialog;
import android.content.Intent;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.os.SystemClock;
import android.provider.DocumentsContract;
import android.widget.Toast;

import java.io.IOException;
import java.io.OutputStream;
import java.net.URI;
import java.util.Locale;

/** Activity-owned save-as flow. A web page can only propose a download. */
final class BrowserDownloads {
    static final int SAVE = 901;
    private final Activity host;
    private AlertDialog prompt;
    private ProgressDialog progress;
    private String pending;
    private BrowserTransfer transfer;

    BrowserDownloads(Activity host) { this.host = host; }

    private void note(String text) {
        if (!host.isDestroyed() && !host.isFinishing()) Toast.makeText(host, text, Toast.LENGTH_LONG).show();
    }

    private static String size(long n) {
        return n < 1048576 ? ((n + 1023) / 1024) + " KiB" :
                String.format(Locale.GERMAN, "%.1f MiB", n / 1048576.0);
    }

    void offer(String url, String agent, String disposition, String mime, long length) {
        if (pending != null || transfer != null || prompt != null || host.isFinishing() || host.isDestroyed()) return;
        URI entry = BrowserPolicy.parse(url);
        if (entry == null || !BrowserTransfer.permitted(mime, disposition)) {
            note("Dieser Download ist gesperrt.");
            return;
        }
        String name = BrowserTransfer.suggestion(entry, disposition);
        if (!BrowserTransfer.permitted(mime, name)) { note("App-Pakete sind hier gesperrt."); return; }
        prompt = new AlertDialog.Builder(host)
                .setTitle("Datei speichern?")
                .setMessage(name + (length > 0 ? " · " + size(length) : "") + "\nhttps://"
                        + entry.getRawAuthority() + "\n\nWähle einen Speicherort auf dem Gerät oder der SD-Karte. "
                        + "Der Download verwendet keine Anmeldedaten. Die Datei wird nicht geöffnet.")
                .setNegativeButton("Abbrechen", null)
                .setPositiveButton("Speicherort wählen", (dialog, button) -> {
                    pending = entry.toASCIIString();
                    Intent save = new Intent(Intent.ACTION_CREATE_DOCUMENT)
                            .addCategory(Intent.CATEGORY_OPENABLE).setType("application/octet-stream")
                            .putExtra(Intent.EXTRA_TITLE, name).putExtra(Intent.EXTRA_LOCAL_ONLY, true);
                    try { host.startActivityForResult(save, SAVE); }
                    catch (RuntimeException unavailable) {
                        pending = null;
                        note("Der Android-Dateidialog ist nicht verfügbar.");
                    }
                }).create();
        prompt.setOnDismissListener(d -> prompt = null);
        prompt.show();
    }

    void result(int result, Intent data) {
        String source = pending;
        pending = null;
        if (source == null || result != Activity.RESULT_OK) return;
        Uri document = data == null ? null : data.getData();
        if (document == null || !"content".equals(document.getScheme())
                || !DocumentsContract.isDocumentUri(host, document)) {
            note("Ungültiges Speicherziel.");
            return;
        }
        BrowserTransfer task = new BrowserTransfer();
        transfer = task;
        progress = new ProgressDialog(host);
        progress.setTitle("ZOCKO · Download");
        progress.setMessage("Verbindung wird hergestellt …");
        progress.setCanceledOnTouchOutside(false);
        progress.setOnCancelListener(d -> task.cancel());
        progress.setButton(AlertDialog.BUTTON_NEGATIVE, "Abbrechen", (d, w) -> task.cancel());
        progress.show();
        new Thread(() -> save(task, source, document), "zocko-browser-download").start();
    }

    private void save(BrowserTransfer task, String url, Uri document) {
        boolean emptyTarget = false, complete = false, removed = false;
        try {
            // CREATE_DOCUMENT chooses a new name. Never truncate a nonempty or unknown-size target.
            try (ParcelFileDescriptor file = host.getContentResolver().openFileDescriptor(document, "rw")) {
                if (file == null || file.getStatSize() != 0) throw new IOException("Not a new file");
                emptyTarget = true;
                try (OutputStream out = new ParcelFileDescriptor.AutoCloseOutputStream(file)) {
                    long[] next = {0};
                    task.fetch(url, out, (count, total) -> {
                        long now = SystemClock.uptimeMillis();
                        if (now < next[0]) return;
                        next[0] = now + 350;
                        String info = size(count) + (total > 0 ? " von " + size(total) : "");
                        host.runOnUiThread(() -> {
                            if (transfer == task && progress != null && progress.isShowing())
                                progress.setMessage(info);
                        });
                    });
                }
            }
            complete = !task.cancelled();
        } catch (IOException | RuntimeException failure) {
            // The URL may contain private query parameters. Never include it in diagnostics.
        } finally {
            if (emptyTarget && !complete) {
                try { removed = DocumentsContract.deleteDocument(host.getContentResolver(), document); }
                catch (Exception ignored) { }
            }
            boolean saved = complete;
            String text = saved ? "Datei gespeichert. Verknüpfte Spieleordner werden bei der Rückkehr neu eingelesen." :
                    (task.cancelled() ? "Download abgebrochen." : "Download fehlgeschlagen. Prüfe Link und Speicherort.")
                    + (emptyTarget && !removed ? " Unvollständige Datei bitte entfernen." : "");
            host.runOnUiThread(() -> {
                if (transfer != task) return;
                if (saved) host.setResult(Activity.RESULT_OK);
                transfer = null;
                if (progress != null) progress.dismiss();
                progress = null;
                note(text);
            });
        }
    }

    void close() {
        if (prompt != null) prompt.dismiss();
        if (transfer != null) transfer.cancel();
        if (progress != null) progress.dismiss();
        transfer = null;
        progress = null;
        pending = null;
    }
}
