package org.zocko.launcher;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.URI;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.DigestOutputStream;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.regex.Pattern;

import javax.net.ssl.HttpsURLConnection;

/** Two fixed public release feeds. No URL, filename or hash is supplied by the UI. */
final class GitHubRelease {
    // The repository keeps its numeric identity when renamed. Only these two
    // names can ever supply an endpoint. Never follow a metadata redirect.
    private static final long REPOSITORY_ID = 1512853468L;

    enum Repository {
        GALAXIO, ZOCKO;
        final String fullName = "NexoWatt/" + name();
        final String api = "https://api.github.com/repos/" + fullName;
        final String downloads = "https://github.com/" + fullName + "/releases/download/";
    }

    private static final String PART = "(?:0|[1-9][0-9]{0,8})";
    private static final Pattern VERSION = Pattern.compile(PART + "[.]" + PART + "[.]" + PART);
    private static final int MAX_METADATA = 1024 * 1024, MAX_APK = 768 * 1024 * 1024;

    final String version;
    final boolean betaChannel;
    private final String url;
    private final int size;
    private final String digest;

    private GitHubRelease(String version, String url, int size, String digest, boolean betaChannel) {
        this.version = version;
        this.betaChannel = betaChannel;
        this.url = url;
        this.size = size;
        this.digest = digest;
    }

    static boolean stable(String version) {
        return version != null && version.length() <= 29 && VERSION.matcher(version).matches();
    }

    boolean newerThan(String installed) {
        if (!stable(installed)) throw new IllegalArgumentException();
        String[] old = installed.split("[.]"), next = version.split("[.]");
        for (int i = 0; i < 3; i++) {
            int diff = Integer.parseInt(next[i]) - Integer.parseInt(old[i]);
            if (diff != 0) return diff > 0;
        }
        return false;
    }

    boolean matches(String action, String requested) {
        return (betaChannel ? "install-beta" : "install").equals(action) && version.equals(requested);
    }

    static GitHubRelease parse(JSONObject meta, boolean beta, Repository repository) throws JSONException {
        if (meta.getBoolean("draft") || (meta.getBoolean("prerelease") && !beta)) return null;
        String tag = meta.getString("tag_name");
        String version = tag.startsWith("v") ? tag.substring(1) : tag;
        if (!stable(version)) return null;
        String name = "ZOCKO-" + version + ".apk";
        String url = repository.downloads + tag + "/" + name;
        JSONArray assets = meta.getJSONArray("assets");
        GitHubRelease release = null;
        for (int i = 0; i < assets.length(); i++) {
            JSONObject asset = assets.getJSONObject(i);
            if (!name.equals(asset.optString("name"))) continue;
            long bytes = asset.getLong("size");
            String digest = asset.optString("digest");
            if (release != null || !"uploaded".equals(asset.optString("state"))
                    || !url.equals(asset.optString("browser_download_url"))
                    || bytes <= 0 || bytes > MAX_APK || !digest.matches("sha256:[0-9a-f]{64}"))
                throw new JSONException("Invalid APK metadata");
            release = new GitHubRelease(version, url, (int) bytes, digest.substring(7), beta);
        }
        return release;
    }

    private static Repository repository() throws IOException, JSONException {
        for (Repository repo : Repository.values()) {
            ByteArrayOutputStream data = new ByteArrayOutputStream();
            if (!fetch(repo.api, MAX_METADATA, data, true)) continue; // Only a 404 permits fallback.
            JSONObject identity = new JSONObject(new String(data.toByteArray(), StandardCharsets.UTF_8));
            if (identity.getLong("id") != REPOSITORY_ID
                    || !repo.fullName.equals(identity.getString("full_name")))
                throw new IOException("Unexpected repository identity");
            return repo;
        }
        throw new IOException("Release repository not found");
    }

    static GitHubRelease latest(boolean beta) throws IOException, JSONException {
        Repository repo = repository();
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        String feed = repo.api + "/releases" + (beta ? "?per_page=20" : "/latest");
        if (!fetch(feed, MAX_METADATA, bytes, true)) return null;
        String metadata = new String(bytes.toByteArray(), StandardCharsets.UTF_8);
        if (!beta) return parse(new JSONObject(metadata), false, repo);
        // Creation order is not version order. A beta user can also move to a newer stable build.
        JSONArray records = new JSONArray(metadata);
        GitHubRelease newest = null;
        for (int i = 0; i < records.length(); i++) {
            GitHubRelease candidate = parse(records.getJSONObject(i), true, repo);
            if (candidate == null) continue;
            if (newest != null && newest.version.equals(candidate.version))
                throw new JSONException("Ambiguous release version");
            if (newest == null || candidate.newerThan(newest.version)) newest = candidate;
        }
        return newest;
    }

    void download(File target) throws IOException {
        MessageDigest sha;
        try {
            sha = MessageDigest.getInstance("SHA-256");
        } catch (NoSuchAlgorithmException unavailable) {
            throw new IOException(unavailable);
        }
        try (DigestOutputStream out = new DigestOutputStream(new FileOutputStream(target), sha)) {
            fetch(url, size, out, false);
        }
        StringBuilder actual = new StringBuilder(64);
        for (byte b : sha.digest()) {
            actual.append(Character.forDigit((b & 255) >> 4, 16));
            actual.append(Character.forDigit(b & 15, 16));
        }
        if (target.length() != size || !digest.contentEquals(actual))
            throw new IOException("Invalid APK digest");
    }

    static boolean allowedLocation(String location) {
        if (location == null || location.length() > 8192) return false;
        try {
            URI uri = URI.create(location);
            return "https".equals(uri.getScheme()) && uri.getPort() == -1
                    && uri.getRawUserInfo() == null && uri.getRawFragment() == null
                    && ("release-assets.githubusercontent.com".equals(uri.getRawAuthority())
                        || "objects.githubusercontent.com".equals(uri.getRawAuthority()));
        } catch (IllegalArgumentException malformed) {
            return false;
        }
    }

    // Bound the caller's total wait even during DNS resolution or a trickling response.
    // The transfer thread only ever writes bytes. It has no installation capability.
    private static boolean fetch(String url, int limit, OutputStream out, boolean metadata)
            throws IOException {
        FutureTask<Boolean> transfer = new FutureTask<>(() -> get(url, limit, out, metadata));
        new Thread(transfer, "ZockoReleaseTransfer").start();
        try {
            return transfer.get(metadata ? 20 : 1200, TimeUnit.SECONDS);
        } catch (TimeoutException | InterruptedException | ExecutionException failed) {
            transfer.cancel(true);
            if (failed instanceof InterruptedException) Thread.currentThread().interrupt();
            throw new IOException(failed);
        }
    }

    private static boolean get(String url, int limit, OutputStream out, boolean metadata)
            throws IOException {
        for (int step = 0; step < 3; step++) {
            HttpsURLConnection connection = (HttpsURLConnection) new URL(url).openConnection();
            try {
                connection.setInstanceFollowRedirects(false);
                connection.setConnectTimeout(8000);
                connection.setReadTimeout(10000);
                connection.setUseCaches(false);
                connection.setRequestProperty("User-Agent", "ZOCKO-Android");
                connection.setRequestProperty("Accept-Encoding", "identity");
                connection.setRequestProperty("Accept", metadata
                        ? "application/vnd.github+json" : "application/octet-stream");
                int code = connection.getResponseCode();
                if (metadata && code == 404) return false;
                if (!metadata && (code == 301 || code == 302 || code == 303 || code == 307 || code == 308)) {
                    String target = connection.getHeaderField("Location");
                    if (!allowedLocation(target)) throw new IOException("Unexpected redirect");
                    url = target;
                    continue;
                }
                if (code != 200 || connection.getContentLengthLong() > limit)
                    throw new IOException("Unexpected response");
                try (InputStream input = connection.getInputStream()) {
                    int n, count = 0;
                    byte[] buf = new byte[32768];
                    while ((n = input.read(buf)) != -1) {
                        if (Thread.currentThread().isInterrupted() || n == 0 || n > limit - count)
                            throw new IOException("Transfer stopped");
                        out.write(buf, 0, n);
                        count += n;
                    }
                    if (!metadata && count != limit) throw new IOException("Incomplete APK");
                }
                return true;
            } finally {
                connection.disconnect();
            }
        }
        throw new IOException("Too many redirects");
    }
}
