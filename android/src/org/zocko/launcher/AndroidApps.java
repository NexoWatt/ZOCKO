package org.zocko.launcher;

import android.content.ActivityNotFoundException;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ActivityInfo;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.net.Uri;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.HashSet;
import java.util.Set;
import java.util.UUID;

/** Local launcher entries and an explicit, user-confirmed handoff to Google Play. */
final class AndroidApps {
    static final String EMPTY = "{\"enabled\":false,\"apps\":[]}";
    private static final String NAMESPACE = "androidAppsNamespace";
    private static final String STORE = "com.android.vending";

    private AndroidApps() {}

    private static boolean installed(ApplicationInfo app) {
        return app != null && app.enabled && (app.flags & ApplicationInfo.FLAG_INSTALLED) != 0
                && (app.flags & ApplicationInfo.FLAG_SUSPENDED) == 0;
    }

    static boolean launchable(Context host, ActivityInfo info) {
        if (info == null || !info.exported || !info.enabled || info.permission != null) return false;
        ApplicationInfo app = info.applicationInfo;
        return installed(app) && AndroidAppPolicy.validPackage(info.packageName)
                && info.packageName.equals(app.packageName) && !info.packageName.equals(host.getPackageName());
    }

    @SuppressWarnings("deprecation")
    static boolean game(ApplicationInfo app) {
        return app.category == ApplicationInfo.CATEGORY_GAME || (app.category == ApplicationInfo.CATEGORY_UNDEFINED
                && (app.flags & ApplicationInfo.FLAG_IS_GAME) != 0);
    }

    private static boolean tv(PackageManager pm) {
        return pm.hasSystemFeature(PackageManager.FEATURE_LEANBACK);
    }

    private static Intent page(String url) {
        return new Intent(Intent.ACTION_VIEW, Uri.parse(url)).setPackage(STORE);
    }

    @SuppressWarnings("deprecation")
    private static boolean systemStore(PackageManager pm) throws PackageManager.NameNotFoundException {
        ApplicationInfo app = pm.getApplicationInfo(STORE, 0);
        // Reject an unrelated user-installed APK impersonating Play on an AOSP device.
        return installed(app) && STORE.equals(app.packageName)
                && (app.flags & (ApplicationInfo.FLAG_SYSTEM | ApplicationInfo.FLAG_UPDATED_SYSTEM_APP)) != 0;
    }

    private static Intent storeHome(PackageManager pm) {
        Intent intent = tv(pm) ? pm.getLeanbackLaunchIntentForPackage(STORE) : null;
        if (intent == null) intent = pm.getLaunchIntentForPackage(STORE);
        if (intent != null && intent.getComponent() != null && STORE.equals(intent.getComponent().getPackageName()))
            return intent.setPackage(STORE);
        // Some TV launchers expose only the official catalog handler.
        Intent catalog = page("https://play.google.com/store/apps");
        ComponentName target = catalog.resolveActivity(pm);
        return target != null && STORE.equals(target.getPackageName()) ? catalog : null;
    }

    static boolean storeAvailable(MainActivity host) {
        try {
            // Some TVs support product pages but expose no launcher icon.
            return systemStore(host.getPackageManager());
        } catch (PackageManager.NameNotFoundException | RuntimeException unavailable) { return false; }
    }

    static boolean openStore(MainActivity host, String packageName) {
        try {
            PackageManager pm = host.getPackageManager();
            if (!systemStore(pm) || !host.foregroundLauncher()) return false;
            if ("".equals(packageName)) {
                Intent intent = storeHome(pm);
                if (intent == null) return false;
                host.startActivity(intent);
                return true;
            }
            String url = AndroidAppPolicy.details(packageName, tv(pm));
            if (url == null) return false;
            try {
                host.startActivity(page(url));
            } catch (ActivityNotFoundException unsupported) {
                // Legacy handlers still go to the same system package, never a browser or chooser.
                if (!host.foregroundLauncher()) return false;
                host.startActivity(page(AndroidAppPolicy.marketDetails(packageName, tv(pm))));
            }
            return true;
        } catch (PackageManager.NameNotFoundException | RuntimeException unavailable) { return false; }
    }

    static boolean enable(MainActivity host, boolean enabled) {
        try {
            SharedPreferences prefs = host.getPreferences(Context.MODE_PRIVATE);
            if (!enabled) prefs.edit().remove(NAMESPACE).apply();
            else if (!AndroidAppPolicy.validId(prefs.getString(NAMESPACE, null)))
                prefs.edit().putString(NAMESPACE, UUID.randomUUID().toString()).apply();
            return true;
        } catch (RuntimeException unavailable) { return false; }
    }

    private static String namespace(MainActivity host) {
        return host.getPreferences(Context.MODE_PRIVATE).getString(NAMESPACE, null);
    }

    static String list(MainActivity host) {
        try {
            JSONArray apps = new JSONArray();
            if (!scan(host, null, apps)) return EMPTY;
            return new JSONObject().put("enabled", true).put("apps", apps).toString();
        } catch (RuntimeException | JSONException unavailable) { return EMPTY; }
    }

    static boolean launch(MainActivity host, String id) {
        if (!AndroidAppPolicy.validId(id)) return false;
        try {
            return scan(host, id, null);
        } catch (RuntimeException | JSONException unavailable) { return false; }
    }

    // Re-query on every launch. The UI can supply only an opaque ID, never a package,
    // component, action or URI. Keep the preferred launcher category on dual-mode apps.
    @SuppressWarnings("deprecation")
    private static boolean scan(MainActivity host, String target, JSONArray apps) throws JSONException {
        String key = namespace(host);
        if (!AndroidAppPolicy.validId(key)) return false;
        PackageManager pm = host.getPackageManager();
        Set<String> seen = new HashSet<>();
        String normal = Intent.CATEGORY_LAUNCHER, leanback = Intent.CATEGORY_LEANBACK_LAUNCHER;
        String[] categories = tv(pm) ? new String[]{leanback, normal} : new String[]{normal, leanback};
        for (String category : categories) {
            Intent query = new Intent(Intent.ACTION_MAIN).addCategory(category);
            for (ResolveInfo item : pm.queryIntentActivities(query, 0)) {
                ActivityInfo info = item.activityInfo;
                if (!launchable(host, info) || STORE.equals(info.packageName) || !seen.add(info.packageName)) continue;
                String id = AndroidAppPolicy.id(key, info.packageName);
                if (target != null) {
                    if (!target.equals(id)) continue;
                    if (!host.foregroundLauncher() || !key.equals(namespace(host))) return false;
                    host.startActivity(query.setComponent(new ComponentName(info.packageName, info.name))
                            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED));
                    return true;
                }
                ApplicationInfo app = info.applicationInfo;
                String label;
                try { label = AndroidAppPolicy.label(app.loadLabel(pm), info.packageName); }
                catch (RuntimeException removed) { continue; }
                boolean stream = app.category == ApplicationInfo.CATEGORY_VIDEO || app.category == ApplicationInfo.CATEGORY_AUDIO
                        || AndroidAppPolicy.streaming(info.packageName);
                String titleId = AndroidAppPolicy.titleId(info.packageName);
                JSONObject entry = new JSONObject().put("id", id).put("name", label)
                        .put("game", titleId != null || game(app)).put("stream", stream);
                if (titleId != null) entry.put("titleId", titleId);
                String service = AndroidAppPolicy.service(info.packageName);
                if (service != null) entry.put("service", service);
                apps.put(entry);
            }
        }
        return target == null && host.foregroundLauncher() && key.equals(namespace(host));
    }
}
