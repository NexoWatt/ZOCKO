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

    /** A catalog gaming page may hide chrome only inside its own provider.
     * Unknown redirects, account pages and sign-in callbacks keep the native bar. */
    static boolean fullscreen(String kind, URI entry, URI visible) {
        if (!"Cloud".equals(kind) && !"Stream".equals(kind)) return false;
        String provider = gameSite(entry);
        return !provider.isEmpty() && provider.equals(gameSite(visible));
    }

    private static String gameSite(URI u) {
        if (u == null || !"https".equalsIgnoreCase(u.getScheme()) || u.getHost() == null
                || u.getRawUserInfo() != null || (u.getPort() != -1 && u.getPort() != 443)) return "";
        String host = u.getHost().toLowerCase(Locale.ROOT);
        String path = u.getPath().toLowerCase(Locale.ROOT);
        String route = (path + "?" + u.getQuery() + "#" + u.getFragment()).toLowerCase(Locale.ROOT);
        if (route.contains("\\") || route.contains("%") || path.contains("..") || path.contains("//")
                || route.matches("(?s).*(?:sign[-_ ]?(?:in|up|out)|log[-_ ]?(?:in|out)|auth|register|account|"
                        + "password|checkout|payment|redirect|callback|consent|token|code=|captcha|challenge).*")) return "";
        if (host.equals("www.xbox.com") || host.equals("play.xbox.com")) {
            if (path.matches("/(?:[a-z]{2}-[a-z]{2}/)?play(?:/.*)?")
                    || host.equals("play.xbox.com") && path.matches("/(?:[a-z]{2}-[a-z]{2}/)?(?:products|launch)/.+"))
                return "xbox";
            return "";
        }
        if (!path.isEmpty() && !path.equals("/") && !path.matches(
                "/(?:home|games?|gamenight|library|detail|play|player|launch|stream|dashboard|app|session)(?:/.*)?")) return "";
        switch (host) {
            case "luna.amazon.de":
            case "luna.amazon.com": return "luna";
            case "cloud.boosteroid.com":
            case "play.geforcenow.com":
            case "pc.shadow.tech": return host;
            default: return "";
        }
    }
}
