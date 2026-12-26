package org.zocko.launcher;

import android.content.Context;
import android.content.Intent;
import android.content.pm.LauncherApps;
import android.content.pm.ShortcutInfo;
import android.os.Process;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

/** Android owns the shortcut targets. The WebView only sees opaque, package-scoped keys. */
final class PcShortcuts {
    private static final String[] PACKAGES = {"app.gamenative", "com.winlator"};
    private static final Object PIN_LOCK = new Object();

    private PcShortcuts() {}

    private static LauncherApps launcher(Context context) {
        LauncherApps service = context.getSystemService(LauncherApps.class);
        return service != null && service.hasShortcutHostPermission() ? service : null;
    }

    static boolean available(Context context) {
        try {
            return launcher(context) != null;
        } catch (RuntimeException unavailable) {
            return false;
        }
    }

    static String runtime(ShortcutInfo info) {
        if (info == null || !Process.myUserHandle().equals(info.getUserHandle())
                || info.getId() == null || info.getId().isEmpty()) return null;
        if ("app.gamenative".equals(info.getPackage())) return "gamenative";
        if ("com.winlator".equals(info.getPackage())) return "winlator";
        return null;
    }

    static String label(ShortcutInfo info) {
        CharSequence raw = info.getShortLabel();
        String text = raw == null ? "" : raw.toString()
                .replaceAll("[\\p{Cc}\\p{Cf}\\p{Zl}\\p{Zp}]+", " ").trim();
        if (text.isEmpty()) return "Windows-Spiel";
        int length = Math.min(96, text.codePointCount(0, text.length()));
        return text.substring(0, text.offsetByCodePoints(0, length));
    }

    private static String key(ShortcutInfo info) {
        String source = info.getPackage() + "\n" + info.getId();
        return "pin:" + UUID.nameUUIDFromBytes(source.getBytes(StandardCharsets.UTF_8))
                .toString().replace("-", "");
    }

    // Read only ZOCKO's own pins for the current Android user. Never query other profiles.
    private static List<ShortcutInfo> pinned(LauncherApps service, String pkg) {
        LauncherApps.ShortcutQuery query = new LauncherApps.ShortcutQuery()
                .setPackage(pkg).setQueryFlags(LauncherApps.ShortcutQuery.FLAG_MATCH_PINNED);
        try {
            return service.getShortcuts(query, Process.myUserHandle());
        } catch (IllegalArgumentException missingPackage) {
            return null;
        }
    }

    static JSONArray list(Context context) {
        JSONArray result = new JSONArray();
        try {
            LauncherApps service = launcher(context);
            if (service == null) return result;
            for (String pkg : PACKAGES) {
                List<ShortcutInfo> pins = pinned(service, pkg);
                if (pins == null) continue;
                for (ShortcutInfo info : pins) {
                    if (runtime(info) == null || !pkg.equals(info.getPackage())
                            || !info.isPinned() || !info.isEnabled()) continue;
                    result.put(new JSONObject().put("id", key(info))
                            .put("name", label(info)).put("runtime", runtime(info)));
                }
            }
        } catch (RuntimeException | JSONException unavailable) {
            // HOME access can change between calls, e.g. while returning from Settings.
        }
        return result;
    }

    static boolean launch(Context context, String id) {
        if (id == null || !id.matches("pin:[a-f0-9]{32}")) return false;
        try {
            LauncherApps service = launcher(context);
            if (service == null) return false;
            for (String pkg : PACKAGES) {
                List<ShortcutInfo> pins = pinned(service, pkg);
                if (pins == null) continue;
                for (ShortcutInfo info : pins) {
                    if (runtime(info) != null && pkg.equals(info.getPackage()) && info.isPinned()
                            && info.isEnabled() && key(info).equals(id)) {
                        service.startShortcut(info, null, null);
                        return true;
                    }
                }
            }
        } catch (RuntimeException unavailable) {
            // The game, app or launcher permission may have been removed.
        }
        return false;
    }

    static boolean unpin(Context context, String id) {
        if (id == null || !id.matches("pin:[a-f0-9]{32}")) return false;
        synchronized (PIN_LOCK) {
            try {
                LauncherApps service = launcher(context);
                if (service == null) return false;
                for (String pkg : PACKAGES) {
                    List<ShortcutInfo> pins = pinned(service, pkg);
                    if (pins == null) continue;
                    List<String> keep = new ArrayList<>();
                    boolean valid = true;
                    for (ShortcutInfo info : pins) {
                        if (runtime(info) == null || !pkg.equals(info.getPackage())
                                || !info.isPinned()) {
                            valid = false;
                            break;
                        }
                        if (!key(info).equals(id)) keep.add(info.getId());
                    }
                    // This API replaces the whole package list. Preserve even disabled pins.
                    if (valid && keep.size() + 1 == pins.size()) {
                        service.pinShortcuts(pkg, keep, Process.myUserHandle());
                        return true;
                    }
                }
            } catch (RuntimeException unavailable) {
                return false;
            }
        }
        return false;
    }

    static LauncherApps.PinItemRequest request(Context context, Intent intent) {
        try {
            if (intent == null || !LauncherApps.ACTION_CONFIRM_PIN_SHORTCUT.equals(intent.getAction()))
                return null;
            LauncherApps service = launcher(context);
            if (service == null) return null;
            LauncherApps.PinItemRequest pin = service.getPinItemRequest(intent);
            if (pin == null || pin.getRequestType() != LauncherApps.PinItemRequest.REQUEST_TYPE_SHORTCUT
                    || !pin.isValid()) return null;
            ShortcutInfo info = pin.getShortcutInfo();
            return runtime(info) != null && info.isEnabled() ? pin : null;
        } catch (RuntimeException invalid) {
            return null;
        }
    }

    static boolean accept(Context context, LauncherApps.PinItemRequest pin) {
        synchronized (PIN_LOCK) {
            try {
                if (!available(context) || pin == null || !pin.isValid()
                        || pin.getRequestType() != LauncherApps.PinItemRequest.REQUEST_TYPE_SHORTCUT)
                    return false;
                ShortcutInfo info = pin.getShortcutInfo();
                return runtime(info) != null && info.isEnabled() && pin.accept();
            } catch (RuntimeException expired) {
                return false;
            }
        }
    }
}
