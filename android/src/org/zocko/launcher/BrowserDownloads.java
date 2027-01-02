package org.zocko.launcher;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.net.Uri;
import android.provider.DocumentsContract;
import android.widget.Toast;

import java.net.URI;
import java.util.Locale;

/** Activity-owned save-as flow. A web page can only propose a download. */
final class BrowserDownloads {
    static final int SAVE = 901;
    private final Activity host;
    private AlertDialog prompt;
    static final int NOTICE = 902;
    private Intent picker;
    private String pending;

    BrowserDownloads(Activity host) { this.host = host; }

    private void note(String text) {
        if (!host.isDestroyed() && !host.isFinishing()) Toast.makeText(host, text, Toast.LENGTH_LONG).show();
    }

    static String size(long n) {
        return n < 1048576 ? ((n + 1023) / 1024) + " KiB" :
                String.format(Locale.GERMAN, "%.1f MiB", n / 1048576.0);
    }

    void offer(String url, String agent, String disposition, String mime, long length) {
        if (pending != null || prompt != null || host.isFinishing() || host.isDestroyed()) return;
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
                    picker = new Intent(Intent.ACTION_CREATE_DOCUMENT)
                            .addCategory(Intent.CATEGORY_OPENABLE).setType("application/octet-stream")
                            .putExtra(Intent.EXTRA_TITLE, name).putExtra(Intent.EXTRA_LOCAL_ONLY, true);
                    if (android.os.Build.VERSION.SDK_INT >= 33 && !host.getPreferences(0).getBoolean("asked", false)
                            && host.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != 0) {
                        host.getPreferences(0).edit().putBoolean("asked",true).apply();
                        host.requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, NOTICE);
                    } else chooseTarget();
                }).create();
        prompt.setOnDismissListener(d -> prompt = null);
        prompt.show();
    }

    // Notifications are optional. A denial must not cancel the save dialog.
    void chooseTarget() {
        Intent save = picker;
        picker = null;
        if (save == null || host.isFinishing() || host.isDestroyed()) return;
        try { host.startActivityForResult(save, SAVE); }
        catch (RuntimeException unavailable) {
            pending = null;
            note("Der Android-Dateidialog ist nicht verfügbar.");
        }
    }

    void result(int result, Intent data) {
        String source = pending;
        pending = null;
        if (result != Activity.RESULT_OK) return;
        if (source == null) {
            note("Browser neu gestartet. Leere Zieldatei prüfen und Download erneut starten.");
            return;
        }
        Uri document = data == null ? null : data.getData();
        if (document == null || !"content".equals(document.getScheme())
                || !DocumentsContract.isDocumentUri(host, document)) {
            note("Ungültiges Speicherziel.");
            return;
        }
        try {
            // Pass the temporary document grant to our private service.
            // No browser state, URL history or long-term folder grant is required.
            Intent intent = new Intent(host, BrowserDownloadService.class)
                    .setData(document).putExtra("source", source)
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
            host.startForegroundService(intent);
            note("Download läuft im Hintergrund. Du kannst zu GALAXIO OS zurückkehren.");
        } catch (RuntimeException unavailable) {
            note("Download konnte nicht gestartet werden. Bitte leere Zieldatei prüfen.");
        }
    }

    void close() {
        if (prompt != null) prompt.dismiss();
        pending = null;
        picker = null;
    }
}
