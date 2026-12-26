package org.zocko.launcher;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Only the regular store/id portion of GameNative's public launch protocol. */
final class PcTarget {
    private static final Pattern TARGET = Pattern.compile(
            "gn:(STEAM|GOG|EPIC|AMAZON|CUSTOM_GAME):([1-9][0-9]{0,9})");

    private PcTarget() {}

    static boolean supports(String runtime, String[] abis) {
        if (abis == null || !("gamenative".equals(runtime) || "winlator".equals(runtime))) return false;
        for (String abi : abis) {
            if ("arm64-v8a".equals(abi) || ("gamenative".equals(runtime) && "armeabi-v7a".equals(abi)))
                return true;
        }
        return false;
    }

    static int appId(String key) {
        if (key == null || key.length() > 28) return 0;
        Matcher target = TARGET.matcher(key);
        if (!target.matches()) return 0;
        try { return Integer.parseInt(target.group(2)); }
        catch (NumberFormatException invalid) { return 0; }
    }

    static String source(String key) {
        return appId(key) != 0 ? key.substring(3, key.lastIndexOf(':')) : null;
    }
}
