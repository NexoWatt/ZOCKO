package org.zocko.launcher;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.net.URLConnection;
import java.net.URLStreamHandler;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.cert.Certificate;
import java.util.Arrays;

import javax.net.ssl.HttpsURLConnection;

/** Run in a separate JVM. All HTTPS responses are local test fixtures. */
public final class GitHubReleaseTest {
    private static final String ASSET = "https://github.com/NexoWatt/ZOCKO/releases/download/"
            + "v0.11.0/ZOCKO-0.11.0.apk";
    private static final String CDN = "https://release-assets.githubusercontent.com/download?sig=ok";
    private static final String SHA = "sha256:ba7816bf8f01cfea414140de5dae2223"
            + "b00361a396177a9cb410ff61f20015ad";
    private static String body = "abc";
    private static String location = CDN;
    private static int status = 200;
    private static final String BETA = "https://api.github.com/repos/NexoWatt/ZOCKO/releases?per_page=20";
    private static JSONArray records = new JSONArray();

    private static JSONObject fixture() throws JSONException {
        JSONObject asset = new JSONObject().put("name", "ZOCKO-0.11.0.apk").put("state", "uploaded")
                .put("size", 3).put("browser_download_url", ASSET).put("digest", SHA);
        return new JSONObject().put("draft", false).put("prerelease", false)
                .put("tag_name", "v0.11.0").put("assets", new JSONArray().put(asset));
    }

    private static JSONObject candidate(String version, boolean beta) throws JSONException {
        return new JSONObject(fixture().toString().replace("0.11.0", version)).put("prerelease", beta);
    }

    private static final class Fake extends HttpsURLConnection {
        Fake(URL url) { super(url); }
        @Override public int getResponseCode() {
            if (getInstanceFollowRedirects()) throw new AssertionError("Automatic redirect");
            if (ASSET.equals(url.toString())) return 302;
            if (CDN.equals(url.toString())) return 200;
            if (BETA.equals(url.toString())) return status;
            if (url.toString().equals("https://api.github.com/repos/NexoWatt/ZOCKO/releases/latest"))
                return status;
            throw new AssertionError(url);
        }
        @Override public String getHeaderField(String name) {
            return "Location".equals(name) ? location : null;
        }
        @Override public InputStream getInputStream() throws IOException {
            try {
                String text = CDN.equals(url.toString()) ? body
                        : BETA.equals(url.toString()) ? records.toString() : fixture().toString();
                return new ByteArrayInputStream(text.getBytes(StandardCharsets.UTF_8));
            } catch (JSONException badTest) { throw new IOException(badTest); }
        }
        @Override public void connect() {}
        @Override public void disconnect() {}
        @Override public boolean usingProxy() { return false; }
        @Override public String getCipherSuite() { return null; }
        @Override public Certificate[] getLocalCertificates() { return null; }
        @Override public Certificate[] getServerCertificates() { return null; }
    }

    private static void reject(String key, Object value) throws JSONException {
        JSONObject meta = fixture();
        meta.getJSONArray("assets").getJSONObject(0).put(key, value);
        try {
            if (GitHubRelease.parse(meta, false) != null) throw new AssertionError(key);
        } catch (JSONException expected) { }
    }

    private static void refuseDownload(GitHubRelease release, File target) {
        try {
            release.download(target);
            throw new AssertionError("Invalid transfer accepted");
        } catch (IOException expected) { }
    }

    public static void main(String[] args) throws Exception {
        URL.setURLStreamHandlerFactory(protocol -> {
            if (!"https".equals(protocol)) return null;
            return new URLStreamHandler() {
                @Override protected URLConnection openConnection(URL url) { return new Fake(url); }
            };
        });
        GitHubRelease release = GitHubRelease.latest(false);
        assert release.version.equals("0.11.0");
        assert release.matches("install", "0.11.0");
        assert !release.matches("install-beta", "0.11.0");
        assert release.newerThan("0.10.0") && !release.newerThan("0.11.0") && !release.newerThan("1.0.0");
        assert GitHubRelease.parse(fixture().put("draft", true), false) == null;
        assert GitHubRelease.parse(fixture().put("prerelease", true), false) == null;
        for (String tag : new String[]{"", "v.1", "v01.2.3", "v0.11.0-rc", "0.11.0+build", "../x"})
            assert GitHubRelease.parse(fixture().put("tag_name", tag), false) == null;
        reject("name", "ZOCKO-0.11.0-debug.apk");
        reject("digest", null);
        reject("digest", "sha256:123");
        reject("size", 0);
        reject("size", 768 * 1024 * 1024 + 1);
        reject("browser_download_url", ASSET.replace("NexoWatt", "other"));
        assert GitHubRelease.latest(true) == null;
        records.put(candidate("1.0.1", true).put("draft", true))
               .put(candidate("2.0.3", true).put("assets", new JSONArray()))
               .put(candidate("0.11.9", true))
               .put(candidate("0.11.10", true))
               .put(candidate("0.11.2", false));
        GitHubRelease beta = GitHubRelease.latest(true);
        assert beta.matches("install-beta", "0.11.10");
        assert !beta.matches("install-beta", "0.11.9");
        assert !beta.matches("install", "0.11.10");
        records.put(candidate("0.12.0", false));
        assert GitHubRelease.latest(true).matches("install-beta", "0.12.0");
        records.put(candidate("0.12.0", true));
        try {
            GitHubRelease.latest(true);
            throw new AssertionError("Ambiguous tag accepted");
        } catch (JSONException expected) { }
        status = 404;
        assert GitHubRelease.latest(false) == null;
        assert GitHubRelease.latest(true) == null;
        File target = File.createTempFile("apk-test-", ".tmp");
        try {
            release.download(target);
            assert Arrays.equals(Files.readAllBytes(target.toPath()), new byte[]{97, 98, 99});
            for (String invalid : new String[]{"ab", "abd", "abcd"}) {
                body = invalid;
                refuseDownload(release, target);
            }
            body = "abc";
            for (String url : new String[]{"http://release-assets.githubusercontent.com/a",
                    "https://objects.githubusercontent.com@untrusted.org/x",
                    "https://objects.githubusercontent.com.example.org/x", "file:///tmp/x"}) {
                location = url;
                refuseDownload(release, target);
            }
        } finally {
            Files.deleteIfExists(target.toPath());
        }
        System.out.println("GitHub release checks passed");
    }
}
