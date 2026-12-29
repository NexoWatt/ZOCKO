package org.zocko.launcher;

import java.nio.charset.StandardCharsets;
import java.util.UUID;
import java.util.regex.Pattern;

/** Data accepted at the local launcher boundary. No Intent strings from JavaScript. */
final class AndroidAppPolicy {
    private static final Pattern PACKAGE = Pattern.compile("[A-Za-z][A-Za-z0-9_]*(?:\\.[A-Za-z][A-Za-z0-9_]*)+");
    private static final Pattern ID = Pattern.compile("[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}");
    private static final Pattern CONTROLS = Pattern.compile("[\\p{Cc}\\p{Cf}\\p{Zl}\\p{Zp}]");

    private AndroidAppPolicy() {}

    static boolean validPackage(String name) {
        return name != null && name.length() <= 255 && PACKAGE.matcher(name).matches();
    }

    private static String storePackage(String name, boolean tv) {
        if (!validPackage(name)) return null;
        if (tv) {
            switch (name) {
                case "com.netflix.mediaclient": name = "com.netflix.ninja"; break;
                case "com.amazon.avod.thirdpartyclient": name = "com.amazon.amazonvideo.livingroom"; break;
                case "com.google.android.youtube": name = "com.google.android.youtube.tv"; break;
                default: break;
            }
        }
        return name;
    }

    static String details(String name, boolean tv) {
        String target = storePackage(name, tv);
        return target == null ? null : "https://play.google.com/store/apps/details?id=" + target;
    }

    static String marketDetails(String name, boolean tv) {
        String target = storePackage(name, tv);
        return target == null ? null : "market://details?id=" + target;
    }

    static boolean validId(String id) {
        return id != null && id.length() == 36 && ID.matcher(id).matches();
    }

    // One random local namespace per opt-in. No list of packages is persisted.
    static String id(String namespace, String name) {
        return UUID.nameUUIDFromBytes((namespace + ":" + name).getBytes(StandardCharsets.UTF_8)).toString();
    }

    static String label(CharSequence text, String name) {
        String title = text == null ? "" : CONTROLS.matcher(text).replaceAll(" ").trim();
        if (title.isEmpty() || title.equals(name)) return "Android-App";
        int length = Math.min(120, title.codePointCount(0, title.length()));
        return title.substring(0, title.offsetByCodePoints(0, length));
    }

    // Only catalog entries with a matching playId may identify installed titles.
    // check_webscreen.py checks this exact allowlist against the bundled catalog.
    static String titleId(String name) {
        if (name == null) return null;
        switch (name) {
            case "com.chucklefish.stardewvalley": return "game_stardew";
            case "com.and.games505.TerrariaPaid": return "game_terraria";
            case "org.openttd.sdl": return "game_openttd";
            case "io.anuke.mindustry": return "game_mindustry";
            case "air.com.midjiwan.polytopia": return "game_polytopia";
            case "com.unciv.app": return "game_unciv";
            case "com.supercell.brawlstars": return "game_brawl";
            case "com.supercell.clashroyale": return "game_clash";
            case "com.epicgames.fortnite": return "stream_fortnite";
            default: return null;
        }
    }

    // Only the four built-in media tiles can refer to an installed service.
    static String service(String name) {
        switch (name) {
            case "com.netflix.mediaclient": case "com.netflix.ninja": return "media_netflix";
            case "com.amazon.avod.thirdpartyclient": case "com.amazon.amazonvideo.livingroom": return "media_prime";
            case "com.google.android.youtube": case "com.google.android.youtube.tv": return "media_youtube";
            case "com.disney.disneyplus": return "media_disney";
            default: return null;
        }
    }

    // Some streaming clients omit their Android media category.
    static boolean streaming(String name) {
        if (service(name) != null) return true;
        switch (name) {
            case "com.google.android.apps.youtube.music":
            case "tv.twitch.android.app": case "com.spotify.music": case "com.spotify.tv.android":
            case "com.nvidia.geforcenow": case "com.boosteroid.streaming":
            case "com.blade.shadowcloudgaming": case "com.antstream.player":
            case "com.playstation.remoteplay": case "com.valvesoftware.steamlink": case "com.limelight":
                return true;
            default: return false;
        }
    }
}
