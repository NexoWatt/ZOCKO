package org.zocko.launcher;

import android.app.Activity;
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
    private final Activity host;
    private final PackageManager packages;

    Pad(Activity activity) {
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
        return "{\"platform\":\"android\",\"apps\":" + apps + "}";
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
        return open(new Intent(Intent.ACTION_VIEW, Uri.parse(url)).addCategory(Intent.CATEGORY_BROWSABLE));
    }

    @JavascriptInterface public boolean launch(String id) {
        if (id == null || host.isFinishing() || host.isDestroyed()) return false;
        try {
            switch (id) {
                case "xbox": return browser("https://www.xbox.com/de-DE/play");
                case "luna": return browser("https://luna.amazon.de/");
                case "geforcenow": return openPackage("com.nvidia.geforcenow")
                        || browser("https://play.geforcenow.com/");
                case "boosteroid": return browser("https://cloud.boosteroid.com/");
                case "shadow": return browser("https://pc.shadow.tech/");
                case "xboxremote": return browser("https://play.xbox.com/remoteplay");
                case "moonlight": return openPackage("com.limelight");
                case "retroarch": return openPackage("com.retroarch.aarch64")
                        || openPackage("com.retroarch") || openPackage("com.retroarch.ra32");
                case "steam": return openPackage("com.valvesoftware.steamlink");
                case "settings": return open(new Intent(Settings.ACTION_SETTINGS));
                case "home": return open(new Intent(Settings.ACTION_HOME_SETTINGS));
                default: return id.startsWith("pkg:") && openPackage(id.substring(4));
            }
        } catch (RuntimeException unavailable) {
            return false;
        }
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
