package org.zocko.launcher;

import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.lang.ref.WeakReference;
import java.util.Arrays;
import java.util.HashSet;
import java.util.concurrent.atomic.AtomicBoolean;

/** Direct distribution only. A check never downloads or starts an installer. */
public final class ApkUpdater {
    private static final String RESULT = "org.zocko.launcher.UPDATE_RESULT";
    private static final int SIGNERS = Build.VERSION.SDK_INT >= 28
            ? PackageManager.GET_SIGNING_CERTIFICATES : PackageManager.GET_SIGNATURES;
    private static volatile WeakReference<ApkUpdater> installing = new WeakReference<>(null);

    private final MainActivity host;
    private final AtomicBoolean busy = new AtomicBoolean();
    private volatile GitHubRelease offer;
    private volatile int sessionId = -1;
    private String current = "";
    private boolean betaChannel;

    ApkUpdater(MainActivity host) { this.host = host; }

    /** Single flight, with an explicit second action bound to the exact checked asset. */
    boolean request(String action, String version) {
        boolean beta = "check-beta".equals(action);
        boolean check = (beta || "check".equals(action)) && "".equals(version);
        GitHubRelease selected = offer;
        if (!check && (selected == null || !selected.matches(action, version))) return false;
        if (!busy.compareAndSet(false, true)) return false;
        host.runOnUiThread(() -> {
            betaChannel = check ? beta : selected.betaChannel;
            if (!host.canUpdate() || (!check && selected != offer)) {
                fail("Öffne GALAXIO OS und prüfe erneut auf Updates.");
                return;
            }
            if (check) offer = null;
            new Thread(() -> run(check ? null : selected, beta), "ZockoUpdate").start();
        });
        return true;
    }

    private void run(GitHubRelease selected, boolean beta) {
        try {
            PackageManager manager = host.getPackageManager();
            PackageInfo installed = manager.getPackageInfo(host.getPackageName(), SIGNERS);
            current = installed.versionName;
            if (selected == null) {
                GitHubRelease latest = GitHubRelease.latest(beta);
                if (latest == null) {
                    finish("none", current, beta ? "Noch keine passende APK auf GitHub verfügbar."
                            : "Noch keine stabile APK auf GitHub verfügbar.");
                } else if (!latest.newerThan(current)) {
                    finish("current", current, "Du hast die aktuelle Version.");
                } else {
                    offer = latest;
                    finish("available", latest.version, "Eine neue APK ist verfügbar.");
                }
                return;
            }
            if (!manager.canRequestPackageInstalls()) {
                host.runOnUiThread(this::sourceSettings);
                return;
            }
            File apk = File.createTempFile("update-", ".apk", host.getCacheDir());
            try {
                selected.download(apk);
                PackageInfo candidate = manager.getPackageArchiveInfo(apk.getPath(), SIGNERS);
                if (!validUpdate(installed, candidate, selected)) {
                    fail("Paket, Version oder Signatur passen nicht zu dieser Installation.");
                    return;
                }
                submit(apk);
            } finally {
                apk.delete();
            }
        } catch (PackageManager.NameNotFoundException | RuntimeException | IOException | JSONException e) {
            fail(selected == null ? "GitHub-Release konnte nicht geprüft werden."
                    : "Download, Prüfung oder Übergabe der APK fehlgeschlagen.");
        }
    }

    private void sourceSettings() {
        try {
            if (host.canUpdate()) {
                host.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse("package:" + host.getPackageName())));
            }
        } catch (RuntimeException unavailable) { /* Explain the missing permission below. */ }
        fail("Erlaube GALAXIO OS in den Android-Einstellungen als Installationsquelle. Prüfe danach erneut.");
    }

    private static Signature[] signers(PackageInfo info) {
        if (Build.VERSION.SDK_INT < 28) return info.signatures;
        return info.signingInfo == null ? null : info.signingInfo.getApkContentsSigners();
    }

    private static long code(PackageInfo info) {
        return Build.VERSION.SDK_INT < 28 ? info.versionCode : info.getLongVersionCode();
    }

    static boolean validUpdate(PackageInfo installed, PackageInfo candidate, GitHubRelease release) {
        if (candidate == null || !installed.packageName.equals(candidate.packageName)
                || !release.version.equals(candidate.versionName)
                || !release.newerThan(installed.versionName) || code(candidate) <= code(installed))
            return false;
        // Exact current signer set. A historical certificate alone cannot authorize an update.
        Signature[] old = signers(installed), next = signers(candidate);
        return old != null && next != null && old.length > 0 && old.length == next.length
                && new HashSet<>(Arrays.asList(old)).equals(new HashSet<>(Arrays.asList(next)));
    }

    private void submit(File apk) throws IOException {
        PackageInstaller installer = host.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams params = new PackageInstaller.SessionParams(
                PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        params.setAppPackageName(host.getPackageName());
        params.setSize(apk.length());
        if (Build.VERSION.SDK_INT >= 31) {
            params.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_REQUIRED);
        }
        // On API 26–30 this unprivileged application requires Android's user confirmation.
        int id = installer.createSession(params);
        boolean committed = false;
        try (PackageInstaller.Session session = installer.openSession(id)) {
            try (InputStream input = new FileInputStream(apk);
                 OutputStream output = session.openWrite("base.apk", 0, apk.length())) {
                byte[] buffer = new byte[32768];
                int n;
                while ((n = input.read(buffer)) != -1) output.write(buffer, 0, n);
                session.fsync(output);
            }
            // PackageInstaller fills EXTRA_STATUS. Keep the mutable intent explicit and private.
            Intent status = new Intent(host, Result.class).setAction(RESULT);
            int flags = PendingIntent.FLAG_CANCEL_CURRENT;
            if (Build.VERSION.SDK_INT >= 31) flags |= PendingIntent.FLAG_MUTABLE;
            PendingIntent reply = PendingIntent.getBroadcast(host, id, status, flags);
            sessionId = id;
            installing = new WeakReference<>(this);
            session.commit(reply.getIntentSender());
            committed = true;
        } finally {
            if (!committed) {
                sessionId = -1;
                installer.abandonSession(id);
            }
        }
    }

    public static final class Result extends BroadcastReceiver {
        @Override public void onReceive(Context context, Intent data) {
            if (!RESULT.equals(data.getAction())) return;
            int id = data.getIntExtra(PackageInstaller.EXTRA_SESSION_ID, -1);
            if (id < 0) return;
            int status = data.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
            ApkUpdater updater = installing.get();
            if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
                boolean match = updater != null && id == updater.sessionId;
                if (match && updater.host.canUpdate()) {
                    try {
                        Intent confirm = data.getParcelableExtra(Intent.EXTRA_INTENT);
                        if (confirm != null) {
                            updater.host.startActivity(confirm);
                            updater.send("installing", updater.offer.version,
                                    "Bestätige die Installation im Android-Dialog.");
                            return;
                        }
                    } catch (RuntimeException unavailable) { /* Abandon the session. */ }
                }
                try { context.getPackageManager().getPackageInstaller().abandonSession(id); }
                catch (RuntimeException ignored) { /* Session already ended. */ }
                if (match) updater.fail("Öffne GALAXIO OS und starte das Update erneut.");
                return;
            }
            if (updater == null || id != updater.sessionId) return;
            if (status == PackageInstaller.STATUS_SUCCESS)
                updater.finish("current", updater.offer.version, "Update installiert.");
            else
                updater.fail(status == PackageInstaller.STATUS_FAILURE_ABORTED
                        ? "Installation abgebrochen." : "Android konnte das Update nicht installieren.");
        }
    }

    private void fail(String message) { finish("error", current, message); }

    private void finish(String state, String version, String message) {
        host.runOnUiThread(() -> {
            sessionId = -1;
            busy.set(false);
            send(state, version, message);
        });
    }

    private void send(String state, String version, String message) {
        try {
            host.updateResult(new JSONObject().put("state", state).put("version", version)
                    .put("channel", betaChannel ? "beta" : "stable")
                    .put("format", "APK").put("message", message));
        } catch (JSONException impossible) { throw new AssertionError(impossible); }
    }
}
