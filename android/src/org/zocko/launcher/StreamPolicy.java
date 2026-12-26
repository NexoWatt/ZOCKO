package org.zocko.launcher;

import java.net.URI;
import java.util.Locale;

/** Restrict web services to HTTPS. No URI permissions, nested installers or custom schemes. */
final class StreamPolicy {
    static URI parse(String raw) {
        if (raw == null || raw.length() > 8192 || raw.indexOf('\\') >= 0) return null;
        try {
            URI u = URI.create(raw);
            if (!"https".equalsIgnoreCase(u.getScheme()) || u.getRawUserInfo() != null
                    || u.getHost() == null || u.getPort() > 65535 || u.getPort() == 0) return null;
            String h = u.getHost().toLowerCase(Locale.ROOT);
            if (h.endsWith(".") || h.equals("appassets.androidplatform.net") || h.equals("play.google.com")
                    || h.equals("localhost") || h.equals("[::1]") || h.startsWith("127.")) return null;
            if (u.getPath().toLowerCase(Locale.ROOT).matches(".*[.](apk|apks|xapk|aab)(/.*)?")) return null;
            return u;
        } catch (IllegalArgumentException ignored) { return null; }
    }

    static boolean pcOrigin(URI u) {
        return u != null && u.getRawFragment() == null && u.getRawQuery() == null
                && ("".equals(u.getPath()) || "/".equals(u.getPath()));
    }

    static boolean sameOrigin(URI u, URI dest) {
        return dest != null && u.getHost().equalsIgnoreCase(dest.getHost()) &&
               (u.getPort() == -1 ? 443 : u.getPort()) == (dest.getPort() == -1 ? 443 : dest.getPort());
    }
}
