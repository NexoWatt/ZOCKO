package org.zocko.launcher;

import java.net.URI;
import java.util.Locale;
import java.util.regex.Pattern;

/** Browser-only restrictions, in addition to the launcher's streaming URL checks. */
final class BrowserPolicy {
    private static final Pattern LABEL = Pattern.compile("[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?");
    private static final String[] LOCAL = {"localhost", "local", "lan", "internal", "home",
            "home.arpa", "invalid", "localdomain"};

    private static boolean unsafe(String s, boolean raw) {
        if (s == null) return false;
        for (int i = 0; i < s.length();) {
            int c = s.codePointAt(i);
            if (Character.isISOControl(c) || Character.getType(c) == Character.FORMAT
                    || Character.getType(c) == Character.SURROGATE || c == 0xfffd
                    || (raw && (Character.isWhitespace(c) || Character.isSpaceChar(c)))) return true;
            i += Character.charCount(c);
        }
        return false;
    }

    static URI parse(String raw) {
        if (raw == null || raw.length() > 2048 || unsafe(raw, true)) return null;
        URI uri = StreamPolicy.parse(raw);
        // Only the isolated browser can show the Play web catalog and device list. Keep
        // streaming WebViews and external installers out of this path.
        if (uri == null && raw.startsWith("https://play.google.com/")) {
            try {
                URI play = URI.create(raw);
                if (raw.equals("https://play.google.com/library/devices")
                        || play.getRawPath().matches("/(?:store(?:/[A-Za-z0-9_-]+)*|googleplaygames|_/PlayStoreUi/data/batchexecute)/?"))
                    uri = play;
            } catch (IllegalArgumentException invalid) { return null; }
        }
        if (uri == null || unsafe(uri.getPath(), false) || unsafe(uri.getQuery(), false)
                || unsafe(uri.getFragment(), false) || uri.toASCIIString().length() > 2048) return null;
        String host = uri.getHost().toLowerCase(Locale.ROOT);
        String authority = host + (uri.getPort() < 0 ? "" : ":" + uri.getPort());
        if (host.length() > 253 || !authority.equalsIgnoreCase(uri.getRawAuthority())) return null;
        for (String domain : LOCAL)
            if (host.equals(domain) || host.endsWith("." + domain)) return null;
        // A nonnumeric final DNS label also excludes Chromium's shortened, octal
        // and hexadecimal IPv4 representations. Never resolve a name on the UI thread.
        String[] parts = host.split("\\.", -1);
        if (parts.length < 2 || !parts[parts.length - 1].matches("[a-z][a-z0-9-]+")) return null;
        for (String part : parts) if (!LABEL.matcher(part).matches()) return null;
        return uri;
    }
}
