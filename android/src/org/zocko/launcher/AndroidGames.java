package org.zocko.launcher;

import android.app.Activity;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.regex.Pattern;

/** Optional local library. Only game names and package IDs reach the bundled UI. */
final class AndroidGames {
    private static final String ENABLED = "showAndroidGames";
    private static final Pattern PACKAGE = Pattern.compile("[A-Za-z][A-Za-z0-9_]*(?:\\.[A-Za-z][A-Za-z0-9_]*)+");

    private AndroidGames() {}

    static boolean enable(Activity host, boolean enabled) {
        try {
            host.getPreferences(Context.MODE_PRIVATE).edit().putBoolean(ENABLED, enabled).apply();
            return true;
        } catch (RuntimeException unavailable) { return false; }
    }

    private static boolean enabled(Activity host) {
        return host.getPreferences(Context.MODE_PRIVATE).getBoolean(ENABLED, false);
    }

    private static boolean valid(String id) {
        return id != null && id.length() <= 255 && PACKAGE.matcher(id).matches();
    }

    @SuppressWarnings("deprecation")
    private static Map<String,ActivityInfo> games(Activity host, String target) {
        Intent launcher = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER);
        if (target != null) launcher.setPackage(target);
        Map<String,ActivityInfo> games = new LinkedHashMap<>();
        for (ResolveInfo item : host.getPackageManager().queryIntentActivities(launcher, 0)) {
            ActivityInfo info = item.activityInfo;
            if (info == null || !info.exported || !info.enabled || info.permission != null) continue;
            ApplicationInfo app = info.applicationInfo;
            if (app == null || !app.enabled || (app.flags & ApplicationInfo.FLAG_INSTALLED) == 0
                    || (app.flags & ApplicationInfo.FLAG_SUSPENDED) != 0) continue;
            if (app.category != ApplicationInfo.CATEGORY_GAME && !(app.category == ApplicationInfo.CATEGORY_UNDEFINED
                    && (app.flags & ApplicationInfo.FLAG_IS_GAME) != 0)) continue;
            String id = app.packageName;
            if (!valid(id) || !id.equals(info.packageName) || id.equals(host.getPackageName())) continue;
            if (target == null || id.equals(target)) games.putIfAbsent(id, info);
        }
        return games;
    }

    static String list(Activity host) {
        try {
            boolean show = enabled(host);
            JSONArray entries = new JSONArray();
            if (show) {
                PackageManager pm = host.getPackageManager();
                for (ActivityInfo info : games(host, null).values()) {
                    String label = info.packageName;
                    try {
                        CharSequence title = info.applicationInfo.loadLabel(pm);
                        if (title != null && title.length() > 0) label = title.toString();
                    } catch (RuntimeException removed) { continue; }
                    entries.put(new JSONObject().put("id", info.packageName).put("name",
                            label.substring(0, label.offsetByCodePoints(0, Math.min(120, label.codePointCount(0, label.length()))))));
                }
            }
            return new JSONObject().put("enabled", show).put("games", entries).toString();
        } catch (RuntimeException | JSONException unavailable) { return "{}"; }
    }

    static boolean play(Activity host, String id) {
        if (!valid(id)) return false;
        try {
            if (!enabled(host)) return false;
            // Revalidate after uninstall, suspension or a package update. Never accept
            // an activity name, an arbitrary Intent or a URI from JavaScript.
            ActivityInfo info = games(host, id).get(id);
            if (info == null) return false;
            Intent intent = Intent.makeMainActivity(new ComponentName(id, info.name))
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED);
            host.startActivity(intent);
            return true;
        } catch (RuntimeException unavailable) { return false; }
    }
}
