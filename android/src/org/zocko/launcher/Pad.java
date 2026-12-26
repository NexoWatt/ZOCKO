package org.zocko.launcher;

import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.net.ConnectivityManager;
import android.net.NetworkCapabilities;
import android.net.Uri;
import android.os.BatteryManager;
import android.provider.Settings;
import android.webkit.JavascriptInterface;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/** Only annotated methods are callable by the bundled document. */
public final class Pad {
    private final MainActivity host;
    private final GameLibrary library;
    private final PackageManager packages;

    Pad(MainActivity activity, GameLibrary games) {
        library = games;
        host = activity;
        packages = activity.getPackageManager();
    }

    private List<ResolveInfo> launchers(String onlyPackage) {
        Intent query = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER);
        if (onlyPackage != null) query.setPackage(onlyPackage);
        List<ResolveInfo> result = new ArrayList<>();
        for (ResolveInfo match : packages.queryIntentActivities(query, 0)) {
            ActivityInfo info = match.activityInfo;
            if (info == null || !info.exported || !info.enabled || !info.applicationInfo.enabled
                    || host.getPackageName().equals(info.packageName)) continue;
            if (onlyPackage == null || onlyPackage.equals(info.packageName)) result.add(match);
        }
        return result;
    }

    @JavascriptInterface public String apps() {
        JSONArray apps = new JSONArray();
        try {
            Set<String> seen = new HashSet<>();
            List<ResolveInfo> entries = launchers(null);
            entries.sort(new ResolveInfo.DisplayNameComparator(packages));
            for (ResolveInfo entry : entries) {
                String pkg = entry.activityInfo.packageName;
                if (!seen.add(pkg)) continue;
                CharSequence label = entry.loadLabel(packages);
                apps.put(new JSONObject().put("id", "pkg:" + pkg)
                        .put("name", label == null ? pkg : label.toString())
                        .put("kind", "local").put("available", true));
            }
        } catch (RuntimeException | JSONException ignored) { /* List may change during enumeration. */ }
        try {
            Set<String> readable = library.grants();
            JSONArray games = library.games(readable);
            JSONObject sd = library.sd.append(games, readable);
            return new JSONObject().put("platform", "android").put("apps", apps)
                    .put("games", games).put("sd", sd).toString();
        } catch (RuntimeException | JSONException unavailable) {
            return "{\"platform\":\"android\",\"apps\":" + apps + ",\"games\":[],"
                    + "\"sd\":{\"connected\":false,\"busy\":false,\"count\":0}}";
        }
    }

    // Recheck launcher visibility on every launch. Never accept components or intent URIs.
    private boolean openPackage(String pkg) {
        if (pkg.isEmpty() || pkg.length() > 255) return false;
        for (ResolveInfo entry : launchers(pkg)) {
            Intent intent = Intent.makeMainActivity(new ComponentName(pkg, entry.activityInfo.name));
            intent.addFlags(Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED);
            if (open(intent)) return true;
        }
        return false;
    }

    private boolean open(Intent intent) {
        try {
            host.getApplicationContext().startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            return true;
        } catch (RuntimeException unavailable) {
            return false;
        }
    }

    private boolean browser(String url) {
        Uri uri = Uri.parse(url);
        return "https".equals(uri.getScheme()) && uri.getHost() != null
                && open(new Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE));
    }

    private boolean active() {
        return !host.isFinishing() && !host.isDestroyed();
    }

    @JavascriptInterface public boolean launch(String id) {
        if (id == null || !active()) return false;
        try {
            if ("settings".equals(id)) return open(new Intent(Settings.ACTION_SETTINGS));
            if ("home".equals(id)) return open(new Intent(Settings.ACTION_HOME_SETTINGS));
            if (id.startsWith("pkg:")) return openPackage(id.substring(4));
            boolean setup = id.startsWith("setup:");
            JSONObject app = library.app(setup ? id.substring(6) : id);
            if (app == null) return false;
            if (setup) return browser(app.optString("setup"));
            JSONArray candidates = app.optJSONArray("android");
            if (candidates != null) {
                for (int i = 0; i < candidates.length(); i++) {
                    if (openPackage(candidates.optString(i))) return true;
                }
            }
            return browser(app.optString("url"));
        } catch (RuntimeException unavailable) {
            return false;
        }
    }

    @JavascriptInterface public boolean pick(String systemId) {
        return active() && library.supports(systemId) && host.pickGames(systemId);
    }

    @JavascriptInterface public boolean sd(String action) {
        return active() && host.sdAction(action);
    }

    @JavascriptInterface public boolean update(String action, String version) {
        return active() && host.updates.request(action, version);
    }

    @JavascriptInterface public String cart(String id) {
        return active() ? library.cart(id) : "";
    }

    @JavascriptInterface public boolean forget(String id) {
        return active() && library.forget(id);
    }

    @JavascriptInterface public boolean play(String id, String emulatorId) {
        if (!active()) return false;
        try {
            Uri uri = library.document(id, emulatorId);
            if (uri == null) return false;
            StarterProvider.Game starter = StarterProvider.find(id);
            JSONArray candidates = library.app(emulatorId).optJSONArray("android");
            if (candidates == null) return false;
            String mime = host.getContentResolver().getType(uri);
            for (int i = 0; i < candidates.length(); i++) {
                String pkg = candidates.optString(i);
                if (starter != null && !starter.allows(pkg)) continue;
                if (pkg.isEmpty() || launchers(pkg).isEmpty()) continue;
                // Some emulators match only a MIME type, others only URI schemes.
                // No unrestricted chooser, raw filesystem path or blanket directory grant.
                for (String type : new String[]{mime, "application/octet-stream", null}) {
                    Intent view = new Intent(Intent.ACTION_VIEW).setPackage(pkg)
                            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                            .setDataAndType(uri, type);
                    if (open(view)) return true;
                }
            }
        } catch (RuntimeException unavailable) { /* Stale permission or removed application. */ }
        return false;
    }

    @JavascriptInterface public String status() {
        int battery = -1;
        boolean charging = false;
        boolean online = false;
        try {
            BatteryManager bm = host.getSystemService(BatteryManager.class);
            if (bm != null) {
                int level = bm.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY);
                if (level >= 0 && level <= 100) battery = level;
                charging = bm.isCharging();
            }
        } catch (RuntimeException ignored) { /* Some handhelds have no battery service. */ }
        try {
            ConnectivityManager cm = host.getSystemService(ConnectivityManager.class);
            if (cm != null) {
                NetworkCapabilities caps = cm.getNetworkCapabilities(cm.getActiveNetwork());
                online = caps != null && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                        && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);
            }
        } catch (RuntimeException ignored) { /* Missing network information counts as offline. */ }
        return "{\"battery\":" + battery + ",\"charging\":" + charging + ",\"online\":" + online + "}";
    }

    @JavascriptInterface public void exit() {
        host.runOnUiThread(host::finish);
    }
}
