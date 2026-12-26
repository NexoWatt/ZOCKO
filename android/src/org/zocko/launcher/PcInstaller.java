package org.zocko.launcher;

import android.app.AlertDialog;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.content.res.AssetManager;
import android.net.Uri;
import android.os.Build;
import android.os.SystemClock;
import android.provider.Settings;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.lang.ref.WeakReference;
import java.net.URL;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;

import javax.net.ssl.HttpsURLConnection;

/** One interactive companion-app installation at a time. Never accepts a URL from WebView. */
public final class PcInstaller {
    private static final String RESULT = "org.zocko.launcher.PC_INSTALL_RESULT";

    // GitHub Releases asset URL, byte count and SHA-256 are pinned together in this build.
    private enum Asset {
        GAME("gamenative", "GameNative 1.4.2", "app.gamenative",
                "https://github.com/utkarshdalal/GameNative/releases/download/v1.4.2/gamenative-v1.4.2.apk",
                575330553, "f23baa74239ece5ff8cc728655ea7ef4167950f679986287b426f88da6d959c8"),
        WINE("winlator", "Winlator 11.3", "com.winlator",
                "https://github.com/brunodev85/winlator/releases/download/v11.3.0/Winlator_11.3.apk",
                157728899, "5593adf02d807874fed7a734bdc90b9bbbdd85aae1f4403c38369f17799630dc");

        final String runtime, title, pkg, url, sha;
        final int bytes;

        Asset(String runtime, String title, String pkg, String url, int bytes, String sha) {
            this.runtime = runtime;
            this.title = title;
            this.pkg = pkg;
            this.url = url;
            this.bytes = bytes;
            this.sha = sha;
        }
    }

    private static volatile PcInstaller active;
    private static String runtime = "", message = "";
    private static int percent;
    private final Asset asset;
    private final WeakReference<MainActivity> owner;
    private AlertDialog consent;
    private volatile int sessionId = -1;
    private volatile boolean cancelled;
    private boolean started, downloading, embedded;

    private PcInstaller(MainActivity host, Asset selected) {
        owner = new WeakReference<>(host);
        asset = selected;
    }

    static synchronized boolean request(MainActivity host, String runtimeId) {
        if (active != null) return false;
        for (Asset match : Asset.values()) {
            if (!match.runtime.equals(runtimeId)) continue;
            PcInstaller job = new PcInstaller(host, match);
            active = job;
            runtime = match.runtime;
            message = "Bitte bestätige die Einrichtung.";
            percent = 0;
            host.runOnUiThread(() -> job.confirm(host));
            return true;
        }
        return false;
    }

    static synchronized JSONObject status() {
        try {
            return new JSONObject().put("busy", active != null).put("runtime", runtime)
                    .put("message", message).put("percent", percent);
        } catch (JSONException impossible) { throw new AssertionError(impossible); }
    }

    static synchronized boolean cancel() {
        if (active == null || !active.downloading || active.cancelled) return false;
        active.cancelled = true;
        message = "Einrichtung wird abgebrochen …";
        return true;
    }

    static synchronized void onDestroy(MainActivity host) {
        PcInstaller job = active;
        if (job == null || job.owner.get() != host) return;
        if (job.consent != null) job.consent.dismiss();
        if (!job.started) job.finish("Einrichtung beendet.");
        else cancel();
    }

    private void finish(String text) {
        synchronized (PcInstaller.class) {
            if (active != this) return;
            message = cancelled ? "Einrichtung abgebrochen." : text;
            active = null;
        }
    }

    private void confirm(MainActivity host) {
        if (active != this) return;
        try {
            if (!host.canUpdate()) { finish("Öffne ZOCKO und versuche es erneut."); return; }
            PackageManager manager = host.getPackageManager();
            try {
                manager.getPackageInfo(asset.pkg, 0);
                finish(asset.title.split(" ")[0] + " ist schon installiert.");
                return;
            } catch (PackageManager.NameNotFoundException missing) { /* Fresh install. */ }
            String[] files = host.getAssets().list("pc");
            if (files != null) {
                for (String file : files) if ((asset.runtime + ".apk").equals(file)) embedded = true;
            }
            boolean allowed = manager.canRequestPackageInstalls();
            String source = embedded
                    ? "Die separate App ist in ZOCKO enthalten und wird vor der Installation geprüft. "
                    : "ZOCKO lädt die separate App von GitHub herunter (ca. "
                        + Math.round(asset.bytes / 1000000.0) + " MB) und prüft die APK. ";
            String description = allowed
                    ? source + "Lass ZOCKO geöffnet. Android fragt vor der Installation erneut nach."
                    : "Erlaube ZOCKO in den Android-Einstellungen als Installationsquelle. "
                        + "Kehre anschließend zurück und wähle die App erneut aus.";
            consent = new AlertDialog.Builder(host).setTitle(asset.title + " einrichten")
                    .setMessage(description).setOnCancelListener(d -> finish("Einrichtung abgebrochen."))
                    .setNegativeButton("Abbrechen", (d, w) -> finish("Einrichtung abgebrochen."))
                    .setPositiveButton(!allowed ? "Einstellungen" : embedded ? "Einrichten" : "Herunterladen", (d, w) -> {
                        consent = null;
                        if (!host.canUpdate()) { finish("Öffne ZOCKO erneut."); return; }
                        if (!allowed) {
                            try {
                                host.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                                        Uri.parse("package:" + host.getPackageName())));
                            } catch (RuntimeException unavailable) { /* Show the same manual steps. */ }
                            finish(description);
                            return;
                        }
                        synchronized (PcInstaller.class) {
                            if (active != this) return;
                            started = downloading = true;
                            message = asset.title + (embedded ? " wird entpackt …" : " wird geladen …");
                        }
                        Context app = host.getApplicationContext();
                        new Thread(() -> run(app), "ZockoCompanion").start();
                    }).show();
        } catch (IOException | RuntimeException unsupported) { finish("Android erlaubt die Installation hier nicht."); }
    }

    private void run(Context app) {
        String failure = embedded ? "Die mitgelieferte APK konnte nicht gelesen werden."
                : "Download fehlgeschlagen. Prüfe Verbindung und freien Speicher.";
        File file = null;
        try {
            // Fixed private cache path replaces any partial file left after a process kill.
            file = new File(app.getCacheDir(), "zocko-companion.apk");
            if (file.exists() && !file.delete()) throw new IOException();
            if (app.getCacheDir().getUsableSpace() < 2L * asset.bytes) {
                failure = "Zu wenig freier Speicher für die Einrichtung.";
                throw new IOException();
            }
            if (!prepare(app, file)) {
                failure = "Größe oder SHA-256 der APK stimmt nicht. Installation gestoppt.";
                throw new IOException();
            }
            failure = "Die APK gehört nicht zur ausgewählten App oder ist inkompatibel.";
            PackageInfo candidate = app.getPackageManager().getPackageArchiveInfo(file.getPath(), 0);
            if (candidate == null || !asset.pkg.equals(candidate.packageName)) throw new IOException();
            synchronized (PcInstaller.class) {
                if (active != this || cancelled) throw new IOException();
                downloading = false;
                percent = 100;
                message = "APK geprüft. Android bereitet die Installation vor …";
            }
            failure = "Android konnte die geprüfte APK nicht übernehmen.";
            submit(app, file);
            return;
        } catch (IOException | NoSuchAlgorithmException | RuntimeException error) {
            // Do not display signed release URLs or exception details to the WebView.
        } finally {
            if (file != null) file.delete();
        }
        finish(failure);
    }

    private boolean prepare(Context app, File target) throws IOException, NoSuchAlgorithmException {
        if (embedded) {
            String path = "pc/" + asset.runtime + ".apk";
            try (InputStream input = app.getAssets().open(path, AssetManager.ACCESS_STREAMING)) {
                return copyVerified(input, target, Long.MAX_VALUE);
            }
        }
        String url = asset.url;
        long deadline = SystemClock.elapsedRealtime() + 30 * 60 * 1000L;
        for (int step = 0; step < 3 && !cancelled; step++) {
            HttpsURLConnection http = (HttpsURLConnection) new URL(url).openConnection();
            try {
                http.setInstanceFollowRedirects(false);
                http.setUseCaches(false);
                http.setConnectTimeout(12000);
                http.setReadTimeout(15000);
                http.setRequestProperty("User-Agent", "ZOCKO-Android");
                http.setRequestProperty("Accept-Encoding", "identity");
                http.setRequestProperty("Accept", "application/octet-stream");
                int code = http.getResponseCode();
                if (code == 301 || code == 302 || code == 303 || code == 307 || code == 308) {
                    url = http.getHeaderField("Location");
                    if (!GitHubRelease.allowedLocation(url)) throw new IOException();
                    continue;
                }
                if (code != 200) throw new IOException();
                long length = http.getContentLengthLong();
                if (length != -1 && length != asset.bytes) return false;
                try (InputStream input = http.getInputStream()) {
                    return copyVerified(input, target, deadline);
                }
            } finally { http.disconnect(); }
        }
        throw new IOException();
    }

    private boolean copyVerified(InputStream in, File target, long deadline)
            throws IOException, NoSuchAlgorithmException {
        MessageDigest sha = MessageDigest.getInstance("SHA-256");
        try (OutputStream out = new FileOutputStream(target)) {
            byte[] buf = new byte[65536];
            int count = 0, n;
            while ((n = in.read(buf)) != -1) {
                if (cancelled || SystemClock.elapsedRealtime() > deadline) throw new IOException();
                if (n <= 0 || n > asset.bytes - count) return false;
                out.write(buf, 0, n);
                sha.update(buf, 0, n);
                count += n;
                synchronized (PcInstaller.class) {
                    percent = Math.min(99, (int) (100L * count / asset.bytes));
                }
            }
        }
        StringBuilder hex = new StringBuilder(64);
        for (byte b : sha.digest()) {
            hex.append(Character.forDigit((b & 255) >> 4, 16));
            hex.append(Character.forDigit(b & 15, 16));
        }
        return target.length() == asset.bytes && asset.sha.contentEquals(hex);
    }

    private void submit(Context app, File apk) throws IOException {
        PackageInstaller installer = app.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams params = new PackageInstaller.SessionParams(
                PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        params.setAppPackageName(asset.pkg);
        params.setSize(asset.bytes);
        if (Build.VERSION.SDK_INT >= 31)
            params.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_REQUIRED);
        int id = installer.createSession(params);
        boolean committed = false;
        try (PackageInstaller.Session session = installer.openSession(id)) {
            try (InputStream input = new FileInputStream(apk);
                 OutputStream output = session.openWrite("base.apk", 0, asset.bytes)) {
                byte[] buffer = new byte[65536];
                int n;
                while ((n = input.read(buffer)) != -1) output.write(buffer, 0, n);
                session.fsync(output);
            }
            Intent status = new Intent(app, Result.class).setAction(RESULT);
            int flags = PendingIntent.FLAG_CANCEL_CURRENT;
            if (Build.VERSION.SDK_INT >= 31) flags |= PendingIntent.FLAG_MUTABLE;
            PendingIntent reply = PendingIntent.getBroadcast(app, id, status, flags);
            synchronized (PcInstaller.class) {
                if (active != this) throw new IOException();
                sessionId = id;
            }
            session.commit(reply.getIntentSender());
            committed = true;
        } finally {
            if (!committed) installer.abandonSession(id);
        }
    }

    public static final class Result extends BroadcastReceiver {
        @Override public void onReceive(Context context, Intent data) {
            if (!RESULT.equals(data.getAction())) return;
            int id = data.getIntExtra(PackageInstaller.EXTRA_SESSION_ID, -1);
            if (id < 0) return;
            int code = data.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
            PcInstaller job = active;
            boolean matches = job != null && id == job.sessionId;
            if (code == PackageInstaller.STATUS_PENDING_USER_ACTION) {
                MainActivity host = matches ? job.owner.get() : null;
                if (host != null && host.canUpdate()) {
                    try {
                        Intent confirm = data.getParcelableExtra(Intent.EXTRA_INTENT);
                        if (confirm != null) {
                            host.startActivity(confirm);
                            synchronized (PcInstaller.class) {
                                message = "Bestätige die Installation im Android-Dialog.";
                            }
                            return;
                        }
                    } catch (RuntimeException unavailable) { /* Discard the pending request. */ }
                }
                try { context.getPackageManager().getPackageInstaller().abandonSession(id); }
                catch (RuntimeException ignored) { /* Session already ended. */ }
                if (matches) job.finish("Lass ZOCKO geöffnet und starte die Installation erneut.");
                return;
            }
            if (!matches) return;
            if (code == PackageInstaller.STATUS_SUCCESS) job.finish(job.asset.title + " installiert.");
            else if (code == PackageInstaller.STATUS_FAILURE_ABORTED) job.finish("Installation abgebrochen.");
            else if (code == PackageInstaller.STATUS_FAILURE_STORAGE) job.finish("Zu wenig Speicherplatz.");
            else if (code == PackageInstaller.STATUS_FAILURE_INCOMPATIBLE)
                job.finish("Diese App ist mit dem Gerät nicht kompatibel.");
            else job.finish("Android konnte die App nicht installieren.");
        }
    }
}
