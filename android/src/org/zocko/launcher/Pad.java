package org.zocko.launcher;

import android.app.ActivityManager;
import android.content.Intent;
import android.net.ConnectivityManager;
import android.net.NetworkCapabilities;
import android.os.BatteryManager;
import android.os.Build;
import android.provider.Settings;
import android.webkit.JavascriptInterface;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.Set;

/** Only annotated methods are callable by the bundled document. */
public final class Pad {
    private final MainActivity host;
    private final GameLibrary library;

    Pad(MainActivity activity, GameLibrary games) {
        library = games;
        host = activity;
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
        JSONObject result = new JSONObject().put("arch", architecture()).put("ramMiB", ramMiB)
                .put("model", model).put("cores", Runtime.getRuntime().availableProcessors());
        if (Build.VERSION.SDK_INT >= 31) result.put("soc", Build.SOC_MODEL);
        try {
            android.view.Display display = host.getWindowManager().getDefaultDisplay();
            android.view.Display.Mode mode = display.getMode();
            result.put("refresh", Math.round(display.getRefreshRate()))
                    .put("width", mode.getPhysicalWidth()).put("height", mode.getPhysicalHeight());
        } catch (RuntimeException ignored) { }
        return result;
    }

    @JavascriptInterface public String apps() {
        try {
            JSONObject result = new JSONObject().put("platform", "android")
                    .put("apps", new JSONArray()).put("hardware", hardware());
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

    @JavascriptInterface public String windows() {
        return active() ? WinLibrary.list(host) : "{}";
    }

    @JavascriptInterface public boolean winAction(String action, String key, int index) {
        return active() && WinLibrary.action(host, action, key, index);
    }

    private boolean active() {
        return !host.isFinishing() && !host.isDestroyed();
    }

    // Only catalog IDs and the explicit, locally configured PC origin are accepted.
    @JavascriptInterface public boolean launch(String id) {
        if (id == null || !active()) return false;
        if ("settings".equals(id) || "home".equals(id)) {
            String action = "home".equals(id) ? Settings.ACTION_HOME_SETTINGS : Settings.ACTION_SETTINGS;
            try { host.startActivity(new Intent(action)); return true; }
            catch (RuntimeException unavailable) { return false; }
        }
        if (id.startsWith("install:") || id.startsWith("setup:") || id.startsWith("pkg:")) return false;
        JSONObject app = library.app(id.startsWith("web:") ? id.substring(4) : id);
        if (app == null || "Emulator".equals(app.optString("kind"))) return false;
        return StreamActivity.open(host, app.optString("url"), false);
    }

    @JavascriptInterface public boolean remotePC(String origin) {
        return active() && StreamActivity.open(host, origin, true);
    }

    @JavascriptInterface public boolean saveCheckpoint(String json) {
        return active() && host.saveCheckpoint(json);
    }

    @JavascriptInterface public boolean probe() {
        return active() && StreamCheck.run(host);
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
        int thermal = -1;
        boolean powerSave = false;
        try {
            android.os.PowerManager pm = host.getSystemService(android.os.PowerManager.class);
            powerSave = pm.isPowerSaveMode();
            if (Build.VERSION.SDK_INT >= 29) thermal = pm.getCurrentThermalStatus();
        } catch (RuntimeException ignored) { }
        return "{\"battery\":" + battery + ",\"charging\":" + charging + ",\"online\":" + online
                + ",\"thermal\":" + thermal + ",\"powerSave\":" + powerSave + "}";
    }

    @JavascriptInterface public void exit() {
        host.runOnUiThread(host::finish);
    }
}
