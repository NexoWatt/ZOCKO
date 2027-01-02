package org.zocko.launcher;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.URI;
import java.net.URLDecoder;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.Locale;
import javax.net.ssl.HttpsURLConnection;

/** One public HTTPS download. No WebView cookies, referrer, credentials or automatic redirects. */
final class BrowserTransfer {
    interface Progress { void bytes(long count, long total); }

    private volatile boolean cancelled;
    private volatile HttpsURLConnection active;

    // Keep unfamiliar extensions such as .nes and .z64 even for application/octet-stream.
    static String suggestion(URI uri, String disposition) {
        String path = uri.getPath();
        String name = path.substring(path.lastIndexOf('/') + 1);
        if (disposition != null && disposition.length() <= 4096) {
            Matcher encoded = Pattern.compile("(?i)(?:^|;)\\s*filename\\*\\s*=\\s*UTF-8'[^']*'([^;]+)")
                    .matcher(disposition);
            Matcher plain = Pattern.compile("(?i)(?:^|;)\\s*filename\\s*=\\s*(?:\"([^\"]+)\"|([^;]+))")
                    .matcher(disposition);
            if (encoded.find()) {
                try { name = URLDecoder.decode(encoded.group(1).trim().replace("+", "%2B"), "UTF-8"); }
                catch (IOException | IllegalArgumentException ignored) { }
            } else if (plain.find()) name = plain.group(1) != null ? plain.group(1) : plain.group(2).trim();
        }
        return filename(name);
    }

    static String filename(String suggested) {
        if (suggested == null) return "GALAXIO-Datei.bin";
        String name = suggested.replaceAll("[^A-Za-z0-9._ -]", "_")
                .replaceAll("^[. ]+|[. ]+$", "").replaceAll("[.]{2,}", "_");
        if (name.isEmpty()) return "GALAXIO-Datei.bin";
        if (name.matches("(?i)(con|prn|aux|nul|com[0-9]|lpt[0-9])([.].*)?")) name = "_" + name;
        if (name.length() <= 120) return name;
        int dot = name.lastIndexOf('.');
        String ext = dot > name.length() - 14 ? name.substring(dot) : "";
        return name.substring(0, 120 - ext.length()).replaceAll("[. ]+$", "") + ext;
    }

    static boolean permitted(String mime, String name) {
        String type = mime == null ? "" : mime.toLowerCase(Locale.ROOT).split(";", 2)[0].trim();
        if (type.equals("text/html") || type.equals("application/xhtml+xml")
                || type.contains("android.package") || type.contains("apk")) return false;
        return name == null || !name.toLowerCase(Locale.ROOT)
                .matches("(?s).*[.](apk|apks|apkm|xapk|aab)([^a-z0-9].*|$)");
    }

    static URI redirect(URI origin, String location) {
        if (location == null || location.isEmpty() || location.length() > 2048) return null;
        try {
            return BrowserPolicy.parse(origin.resolve(location).toString());
        } catch (IllegalArgumentException invalid) { return null; }
    }

    void cancel() {
        cancelled = true;
        HttpsURLConnection connection = active;
        if (connection != null) {
            new Thread(connection::disconnect, "zocko-download-cancel").start();
        }
    }

    boolean cancelled() { return cancelled; }

    private void check() throws IOException {
        if (cancelled || Thread.currentThread().isInterrupted()) throw new IOException("Cancelled");
    }

    void copy(InputStream input, OutputStream output, long expected, Progress progress) throws IOException {
        byte[] buffer = new byte[128 * 1024];
        long count = 0;
        for (;;) {
            check();
            int length = input.read(buffer);
            if (length == -1) break;
            if (length == 0 || (expected >= 0 && length > expected - count))
                throw new IOException("Invalid response size");
            check();
            output.write(buffer, 0, length);
            count += length;
            progress.bytes(count, expected);
        }
        check();
        if (count == 0 || (expected >= 0 && count != expected)) throw new IOException("Incomplete response");
        output.flush();
    }

    void fetch(String url, OutputStream output, Progress progress) throws IOException {
        URI target = BrowserPolicy.parse(url);
        for (int hop = 0; hop <= 5 && target != null; hop++) {
            check();
            HttpsURLConnection connection = (HttpsURLConnection) target.toURL().openConnection();
            active = connection;
            try {
                connection.setInstanceFollowRedirects(false);
                connection.setUseCaches(false);
                connection.setConnectTimeout(15000);
                connection.setReadTimeout(30000);
                connection.setRequestProperty("Accept-Encoding", "identity");
                connection.setRequestProperty("User-Agent", "ZOCKO-Download");
                check();
                int status = connection.getResponseCode();
                if (status == 301 || status == 302 || status == 303 || status == 307 || status == 308) {
                    target = redirect(target, connection.getHeaderField("Location"));
                    continue;
                }
                if (status != 200 || !permitted(connection.getContentType(),
                        connection.getHeaderField("Content-Disposition"))) throw new IOException("Rejected download");
                try (InputStream input = connection.getInputStream()) {
                    copy(input, output, connection.getContentLengthLong(), progress);
                }
                return;
            } finally {
                active = null;
                connection.disconnect();
            }
        }
        throw new IOException("Invalid or excessive redirection");
    }
}
