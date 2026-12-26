package org.zocko.launcher;

import android.app.ActivityManager;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.net.ConnectivityManager;
import android.net.NetworkCapabilities;
import android.net.Uri;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.webkit.JavascriptInterface;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.regex.Pattern;

/** Only annotated methods are callable by the bundled document. */
public final class Pad {
    private static final Pattern PLAY_ID =
            Pattern.compile("[a-zA-Z][a-zA-Z0-9_]*(?:[.][a-zA-Z][a-zA-Z0-9_]*)+");
    private static final String PLAY_DETAILS = "https://play.google.com/store/apps/details?id=";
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
            if (info == null || !info.exported || !info.enabled || info.applicationInfo == null
                    || !info.applicationInfo.enabled
                    || host.getPackageName().equals(info.packageName)) continue;
            if (onlyPackage == null || onlyPackage.equals(info.packageName)) result.add(match);
        }
        return result;
    }

    private static String architecture() {
        String[] abis = Build.SUPPORTED_ABIS;
        if (abis == null || abis.length == 0) return "other";
        switch (abis[0]) {
            case "arm64-v8a": return "arm64";
            case "armeabi-v7a":
            case "armeabi": return "arm";
            case "x86_64": return "x86_64";
            case "x86": return "x86";
            default: return "other";
        }
    }

    // Display locally in the launcher. No device ID, serial or build fingerprint.
    private JSONObject hardware() throws JSONException {
        int ramMiB = 0;
        try {
            ActivityManager manager = host.getSystemService(ActivityManager.class);
            if (manager != null) {
                ActivityManager.MemoryInfo memory = new ActivityManager.MemoryInfo();
                manager.getMemoryInfo(memory);
                long total = memory.totalMem / (1024 * 1024);
                if (total > 0 && total <= Integer.MAX_VALUE) ramMiB = (int) total;
            }
        } catch (RuntimeException ignored) { /* RAM reporting is optional. */ }
        String model = Build.MODEL == null ? "" : Build.MODEL.trim();
        if (model.length() > 48) model = model.substring(0, Character.isHighSurrogate(model.charAt(47)) ? 47 : 48);
        return new JSONObject().put("arch", architecture()).put("ramMiB", ramMiB).put("model", model);
    }

    // Older titles can still advertise android:isGame without an app category.
    @SuppressWarnings("deprecation")
    private static boolean isGame(ApplicationInfo info) {
        return info.category == ApplicationInfo.CATEGORY_GAME
                || (info.flags & ApplicationInfo.FLAG_IS_GAME) != 0;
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
                        .put("isGame", isGame(entry.activityInfo.applicationInfo))
                        .put("kind", "local").put("available", true));
            }
        } catch (RuntimeException | JSONException ignored) { /* List may change during enumeration. */ }
        try {
            JSONObject result = new JSONObject().put("platform", "android")
                    .put("apps", apps).put("hardware", hardware());
            try { result.put("pc", pcState()); }
            catch (RuntimeException | JSONException ignored) { /* Keep the rest of the library available. */ }
            try {
                Set<String> readable = library.grants();
                JSONArray games = library.games(readable);
                JSONObject sd = library.sd.append(games, readable);
                return result.put("games", games).put("sd", sd).toString();
            } catch (RuntimeException | JSONException unavailable) {
                return result.put("games", new JSONArray()).put("sd", new JSONObject()
                        .put("connected", false).put("busy", false).put("count", 0)).toString();
            }
        } catch (JSONException invalid) {
            return "{\"platform\":\"android\",\"apps\":[],\"games\":[]}";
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

    // Keep Microsoft sign-in and the stream in the user's browser, outside the JS bridge.
    // Browsers without Custom Tabs support can open this as a normal HTTPS page.
    private boolean streamTab(String url) {
        if (!url.startsWith("https://play.xbox.com/") && !url.startsWith("https://www.xbox.com/"))
            return false;
        Intent view = new Intent(Intent.ACTION_VIEW, Uri.parse(url)).addCategory(Intent.CATEGORY_BROWSABLE);
        view.setSelector(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_APP_BROWSER));
        Bundle extras = new Bundle();
        extras.putBinder("android.support.customtabs.extra.SESSION", null);
        view.putExtras(extras);
        view.putExtra("android.support.customtabs.extra.TOOLBAR_COLOR", 0xff101521);
        try {
            host.startActivity(view);
            return true;
        } catch (RuntimeException unavailable) {
            return browser(url, true);
        }
    }

    private boolean browser(String url, boolean browserOnly) {
        Uri uri = Uri.parse(url);
        if (!"https".equals(uri.getScheme()) || uri.getHost() == null) return false;
        if (!browserOnly && url.startsWith(PLAY_DETAILS)) {
            // Both game and client installation go through the store UI.
            if (open(new Intent(Intent.ACTION_VIEW, uri).setPackage("com.android.vending")))
                return true;
            browserOnly = true;
        }
        Intent view = new Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE);
        // Ask for a browser rather than handing a verified App Link back to its native client.
        if (browserOnly) view.setSelector(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_APP_BROWSER));
        return open(view);
    }

    // Only the packaged catalog supplies the game ID. Never accept a URL or APK.
    private boolean catalogGame(String key, boolean install) {
        JSONObject app = library.app(key);
        Object value = app == null ? null : app.opt("playId");
        if (!(value instanceof String)) return false;
        String pkg = (String) value;
        if (pkg.length() > 255 || !PLAY_ID.matcher(pkg).matches()) return false;
        return install ? browser(PLAY_DETAILS + pkg, false) : openPackage(pkg);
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
            if (id.startsWith("install:")) return catalogGame(id.substring(8), true);
            if (id.startsWith("game:")) return catalogGame(id.substring(5), false);
            boolean setup = id.startsWith("setup:");
            boolean web = id.startsWith("web:");
            JSONObject app = library.app(setup ? id.substring(6) : web ? id.substring(4) : id);
            if (app == null) return false;
            if (setup || web) return browser(app.optString(setup ? "setup" : "url"), web);
            if ("xboxremote".equals(id) || "xbox".equals(id) || "xbox_all".equals(id)
                    || "Stream".equals(app.optString("kind")))
                return streamTab(app.optString("url"));
            JSONArray candidates = app.optJSONArray("android");
            if (candidates != null) {
                for (int i = 0; i < candidates.length(); i++) {
                    if (openPackage(candidates.optString(i))) return true;
                }
            }
            return browser(app.optString("url"), false);
        } catch (RuntimeException unavailable) {
            return false;
        }
    }

    // Only opaque launcher pins and strictly typed GameNative game ids cross the WebView boundary.
    // In particular, never accept paths, commands, arbitrary APK URLs or launch parameters.
    @JavascriptInterface public boolean pcGame(String key) {
        if (!active() || key == null) return false;
        if (key.startsWith("pin:")) return PcShortcuts.launch(host, key);
        int id = PcTarget.appId(key);
        if (id == 0) return false;
        try {
            if (launchers("app.gamenative").isEmpty()) return false;
            return open(new Intent("app.gamenative.LAUNCH_GAME")
                    .setClassName("app.gamenative", "app.gamenative.MainActivity")
                    .putExtra("app_id", id).putExtra("game_source", PcTarget.source(key))
                    .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP));
        } catch (RuntimeException unavailable) {
            return false;
        }
    }

    @JavascriptInterface public boolean pcAction(String action) {
        if (!active() || action == null || action.length() > 60) return false;
        try {
            if ("cancel-install".equals(action)) return PcInstaller.cancel();
            if ("cancel-files".equals(action)) return PcFiles.cancel();
            if ("compat".equals(action)) return browser("https://gamenative.app/compatibility", true);
            if ("gamenative-web".equals(action)) return browser("https://gamenative.app/", true);
            if ("winlator-web".equals(action)) return browser("https://github.com/brunodev85/winlator/releases", true);
            if (action.startsWith("unpin:")) return PcShortcuts.unpin(host, action.substring(6));
            if (PcFiles.status().optBoolean("busy") || PcInstaller.status().optBoolean("busy")) return false;
            if ("files".equals(action)) return host.pcFiles();
            if ("gamenative".equals(action)) return openPackage("app.gamenative");
            if ("winlator".equals(action)) return openPackage("com.winlator");
            if ("install-gamenative".equals(action) || "install-winlator".equals(action)) {
                String runtime = action.substring(8);
                String pkg = "gamenative".equals(runtime) ? "app.gamenative" : "com.winlator";
                return launchers(pkg).isEmpty() && PcTarget.supports(runtime, Build.SUPPORTED_ABIS)
                        && PcInstaller.request(host, runtime);
            }
        } catch (RuntimeException unavailable) {
            return false;
        }
        return false;
    }

    @JavascriptInterface public String pcStatus() {
        try {
            return new JSONObject().put("installer", PcInstaller.status()).put("files", PcFiles.status())
                    .toString();
        } catch (JSONException | RuntimeException ignored) { return "{}"; }
    }

    private JSONObject pcState() throws JSONException {
        JSONObject pc = new JSONObject().put("sdk", Build.VERSION.SDK_INT)
                .put("home", PcShortcuts.available(host)).put("pins", PcShortcuts.list(host));
        for (String id : new String[]{"gamenative","winlator"}) {
            String pkg = "gamenative".equals(id) ? "app.gamenative" : "com.winlator";
            JSONObject state = new JSONObject().put("supported", PcTarget.supports(id, Build.SUPPORTED_ABIS))
                    .put("installed", !launchers(pkg).isEmpty());
            try {
                String[] assets = host.getAssets().list("pc");
                state.put("bundled", assets != null && java.util.Arrays.asList(assets).contains(id + ".apk"));
            } catch (java.io.IOException ignored) { /* Small download build. */ }
            try { state.put("version", packages.getPackageInfo(pkg, 0).versionName); }
            catch (PackageManager.NameNotFoundException | RuntimeException ignored) { }
            pc.put(id, state);
        }
        return pc;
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
