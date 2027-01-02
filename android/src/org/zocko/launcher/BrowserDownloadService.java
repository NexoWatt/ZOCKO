package org.zocko.launcher;

import android.app.AlertDialog;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.ParcelFileDescriptor;
import android.os.SystemClock;
import android.provider.DocumentsContract;
import android.widget.Toast;

import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayDeque;
import java.util.UUID;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

/** One private, user-initiated download queue in the launcher process, independent of WebView. */
public final class BrowserDownloadService extends Service {
    private static final String CHANNEL = "zocko.web.downloads";
    private static final int ID = 419;
    static final String PENDING = "web-downloads-incomplete";
    private static final Set<Uri> targets = ConcurrentHashMap.newKeySet();
    // Main thread only. The launcher unregisters when paused. Never hold a browser activity.
    static MainActivity listener;
    static boolean changed;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ArrayDeque<Job> queue = new ArrayDeque<>();
    private boolean closed;
    private int latest;
    private static Job active;
    private static String detail = "Kein laufender Download.";

    // Also available on handhelds without a notification drawer or permission.
    static void show(MainActivity activity) {
        activity.runOnUiThread(() -> {
            if (!activity.canUpdate()) return;
            Job current = active;
            AlertDialog.Builder builder = new AlertDialog.Builder(activity)
                    .setTitle("Web-Downloads").setMessage(detail).setPositiveButton("Schließen", null);
            if (current != null) builder.setNegativeButton("Download abbrechen", (dlg, which) -> {
                if (active == current) current.transfer.cancel();
            });
            AlertDialog dialog = builder.show();
            if (current != null) dialog.getWindow().getDecorView().postDelayed(new Runnable() {
                @Override public void run() {
                    if (!dialog.isShowing() || activity.isFinishing() || activity.isDestroyed()) return;
                    if (current != active) {
                        dialog.dismiss();
                        return;
                    }
                    dialog.setMessage(detail);
                    dialog.getWindow().getDecorView().postDelayed(this, 750);
                }
            }, 750);
        });
    }

    private static String marker(Uri key) {
        // Retain only an opaque document identity. No URL or file grant.
        return UUID.nameUUIDFromBytes(key.toString().getBytes(StandardCharsets.UTF_8)).toString();
    }

    static boolean writing(SharedPreferences pending, String authority, String id) {
        Uri value = DocumentsContract.buildDocumentUri(authority, id);
        return targets.contains(value) || pending.contains(marker(value));
    }

    private static final class Job {
        final BrowserTransfer transfer = new BrowserTransfer();
        final String source;
        final Uri target;
        final int id;
        Job(String source, Uri target, int id) {
            this.source = source;
            this.target = target;
            this.id = id;
        }
    }

    @Override public IBinder onBind(Intent intent) { return null; }

    @Override public void onCreate() {
        super.onCreate();
        getSystemService(NotificationManager.class).createNotificationChannel(
                new NotificationChannel(CHANNEL, "Web-Downloads", NotificationManager.IMPORTANCE_LOW));
    }

    private Notification status(Job job, long bytes, long total) {
        Intent cancel = new Intent(this, BrowserDownloadService.class)
                .setAction("cancel").putExtra("id", job.id);
        PendingIntent stop = PendingIntent.getService(this, job.id, cancel,
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        detail = BrowserDownloads.size(bytes) + (total > 0 ? " von " + BrowserDownloads.size(total) : "")
                + (queue.size() > 1 ? " · " + (queue.size() - 1) + " warten" : "");
        return new Notification.Builder(this, CHANNEL)
                .setSmallIcon(android.R.drawable.stat_sys_download)
                .setContentTitle("GALAXIO OS · Download").setContentText(detail)
                .setOnlyAlertOnce(true).setOngoing(true)
                .setProgress(100, total > 0 ? (int)(100.0 * bytes / total) : 0, total <= 0)
                .addAction(new Notification.Action.Builder(null, "Abbrechen", stop).build()).build();
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        latest = startId;
        if (intent != null && "cancel".equals(intent.getAction())) {
            Job job = queue.peek();
            if (job != null && job.id == intent.getIntExtra("id", -1)) job.transfer.cancel();
        } else if (intent != null) {
            Uri doc = intent.getData();
            String source = intent.getStringExtra("source");
            if (doc != null && "content".equals(doc.getScheme()) && DocumentsContract.isDocumentUri(this, doc)
                    && BrowserPolicy.parse(source) != null && targets.add(key(doc))) {
                queue.add(new Job(source, doc, startId));
                if (queue.size() == 1) next();
            }
        }
        if (queue.isEmpty()) stopSelf(startId);
        return START_NOT_STICKY;
    }

    private static Uri key(Uri doc) {
        return DocumentsContract.buildDocumentUri(doc.getAuthority(), DocumentsContract.getDocumentId(doc));
    }

    private void next() {
        Job job = queue.peek();
        if (job == null) {
            stopForeground(STOP_FOREGROUND_REMOVE);
            stopSelf(latest);
            return;
        }
        active = job;
        try {
            startForeground(ID, status(job, 0, -1));
            new Thread(() -> save(job), "ZockoWebDownload").start();
        } catch (RuntimeException unavailable) {
            finish(job, false, "Download-Dienst nicht verfügbar. Bitte leere Zieldatei prüfen.");
        }
    }

    private void save(Job job) {
        boolean emptyTarget = false, complete = false, removed = false;
        SharedPreferences pending = getSharedPreferences(PENDING, MODE_PRIVATE);
        String mark = marker(key(job.target));
        try {
            // Only a new, empty document selected by the user may be written or removed.
            try (ParcelFileDescriptor file = getContentResolver().openFileDescriptor(job.target, "rw")) {
                if (file == null || file.getStatSize() != 0) throw new IOException("Not a new file");
                emptyTarget = true;
                if (!pending.edit().putBoolean(mark, true).commit()) throw new IOException("No storage");
                try (OutputStream out = new ParcelFileDescriptor.AutoCloseOutputStream(file)) {
                    long[] next = {0};
                    job.transfer.fetch(job.source, out, (count, total) -> {
                        long now = SystemClock.uptimeMillis();
                        if (now < next[0]) return;
                        next[0] = now + 1000;
                        main.post(() -> {
                            if (!closed && queue.peek() == job) {
                                try { getSystemService(NotificationManager.class).notify(ID, status(job, count, total)); }
                                catch (RuntimeException unavailable) { /* in-app progress remains available */ }
                            }
                        });
                    });
                }
            }
            complete = !job.transfer.cancelled();
        } catch (IOException | RuntimeException ignored) {
            // Never report a source URL or document ID.
        } finally {
            if (emptyTarget && !complete) {
                try { removed = DocumentsContract.deleteDocument(getContentResolver(), job.target); }
                catch (Exception ignored) { }
            }
            if (complete || removed) pending.edit().remove(mark).commit();
            boolean saved = complete;
            String message = saved ? "Download abgeschlossen. Datei gespeichert." :
                    (job.transfer.cancelled() ? "Download abgebrochen." : "Download fehlgeschlagen. Link und Speicherort prüfen.")
                    + (emptyTarget && !removed ? " Unvollständige Datei bitte entfernen." : "");
            main.post(() -> finish(job, saved, message));
        }
    }

    private void finish(Job job, boolean saved, String message) {
        if (closed) return;
        targets.remove(key(job.target));
        active = null;
        detail = message;
        queue.remove();
        if (saved) {
            changed = true;
            if (listener != null) listener.refreshDownloads();
        }
        Toast.makeText(this, message, Toast.LENGTH_LONG).show();
        next();
    }

    @Override public void onTimeout(int startId, int type) {
        stopForeground(STOP_FOREGROUND_REMOVE);
        stopSelf();
    }

    @Override public void onDestroy() {
        closed = true;
        if (active != null) {
            active = null;
            detail = "Download unterbrochen. Speicherort prüfen.";
        }
        for (Job job : queue) {
            job.transfer.cancel();
            targets.remove(key(job.target));
        }
        queue.clear();
        super.onDestroy();
    }
}
