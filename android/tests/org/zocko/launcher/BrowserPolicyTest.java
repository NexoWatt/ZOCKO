package org.zocko.launcher;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.net.URI;
import java.util.Arrays;

public final class BrowserPolicyTest {
    private static void download() throws IOException {
        URI base = BrowserPolicy.parse("https://store.example/releases/index?token=sample");
        assert "https://store.example/files/demo.zip".equals(BrowserTransfer.redirect(base, "../files/demo.zip").toString());
        assert "https://cdn.example/demo.zip".equals(BrowserTransfer.redirect(base, "//cdn.example/demo.zip").toString());
        for (String location : new String[]{null, "", "http://cdn.example/file", "file:///etc", "https://localhost/a",
                "https://127.0.0.1/a", "https://user:pass@other.example", "https://other.example/app.apk",
                "javascript:alert(1)", "https://broken.example/%0d"}) {
            assert BrowserTransfer.redirect(base, location) == null : location;
        }
        assert !BrowserTransfer.permitted("application/vnd.android.package-archive", "file.zip");
        assert !BrowserTransfer.permitted("text/html; charset=utf-8", "login.html");
        assert !BrowserTransfer.permitted("application/octet-stream", "attachment; filename=demo.APK");
        assert !BrowserTransfer.permitted("application/octet-stream", "app.apk.bin");
        assert BrowserTransfer.permitted("application/zip", "demo.zip");
        for (String bad : new String[]{null, "", "..", "../bad/..", "file://evil", ".hidden", "X\\a", "\r\nfile"}) {
            String name = BrowserTransfer.filename(bad);
            assert name.matches("[A-Za-z0-9_-][A-Za-z0-9._ -]{0,119}") && !name.contains("..") : name;
        }
        assert "_CON.txt".equals(BrowserTransfer.filename("CON.txt"));
        assert "test.nes".equals(BrowserTransfer.suggestion(URI.create("https://games.example/test.nes?q=1"), null));
        assert "test.z64".equals(BrowserTransfer.suggestion(base, "attachment; filename=\"test.z64\""));
        assert "Test Demo.gba".equals(BrowserTransfer.suggestion(base, "attachment; filename*=UTF-8''Test%20Demo.gba"));
        assert BrowserTransfer.filename(new String(new char[400]).replace('\0', 'b')+".zip").endsWith(".zip");
        byte[] sample = new byte[380000];
        Arrays.fill(sample, (byte) 7);
        ByteArrayOutputStream copy = new ByteArrayOutputStream();
        BrowserTransfer task = new BrowserTransfer();
        task.copy(new ByteArrayInputStream(sample), copy, -1, (n, total) -> {});
        assert Arrays.equals(sample, copy.toByteArray());
        for (int size : new int[]{0, sample.length - 1, sample.length + 1}) {
            copy.reset();
            try {
                task.copy(new ByteArrayInputStream(sample), copy, size, (n, total) -> {});
                throw new AssertionError("Mismatching response size accepted");
            } catch (IOException expected) { }
        }
        copy.reset();
        try {
            task.copy(new ByteArrayInputStream(sample), copy, sample.length, (n, total) -> task.cancel());
            throw new AssertionError("Cancelled transfer accepted");
        } catch (IOException expected) {
            assert copy.size() < sample.length;
        }
    }

    public static void main(String[] args) throws IOException {
        download();
        for (String url : new String[]{"https://example.org", "HTTPS://GAMES.example.ORG:8443/path?q=ab%20cd",
                "https://xn--bcher-kva.example/abc#Teil", "https://www.example.org/?a=1&b=2",
                "https://a.example/ab@cd", "https://example.org:443/über"}) {
            assert BrowserPolicy.parse(url) != null : url;
        }
        for (String url : new String[]{"https://play.google.com/library/devices",
                "https://play.google.com/store/apps?hl=de",
                "https://play.google.com/store/games", "https://play.google.com/store/apps/details?id=com.netflix.ninja",
                "https://play.google.com/store/search?q=Spiel&c=apps", "https://play.google.com/googleplaygames?hl=de"}) {
            assert BrowserPolicy.parse(url) != null : url;
            assert StreamPolicy.parse(url) == null : url;
        }
        for (String url : new String[]{null, "", "http://example.org", "//example.org", "intent://example.org",
                "market://details?id=org.example", "https://play.google.com/store/apps/file.apk",
                "http://play.google.com/library/devices", "https://play.google.com/library/devices/extra",
                "https://play.google.com/library/devices?target=other", "https://play.google.com/library/devices#foo",
                "https://play.google.com/library/%64evices", "https://play.google.com/library/../devices",
                "https://play.google.com/library/apps", "https://play.google.com:8080/library/devices",
                "https://play.google.com/store/apps/%2e%2e/install", "https://play.google.com/store/apps?id=%0a",
                "https://play.google.com/store/../install", "https://play.google.com/install",
                "https://play.google.com/store/apps?x=%", "https://play.google.com:8080/store/apps",
                "file:///etc", "javascript:alert(1)", "data:text/html,test", "content://example.org/a",
                "https://127.0.0.1", "https://[::1]", "https://1.2.3.4", "https://0x7f.0x1/",
                "https://0x7f000001", "https://2130706433/", "https://0177.1/", "https://10.0.0.1:443/",
                "https://localhost", "https://x.localhost", "https://x.local", "https://x.lan",
                "https://x.internal", "https://x.home", "https://home.arpa", "https://x.home.arpa",
                "https://appassets.androidplatform.net/", "https://w-a.zocko.invalid/",
                "https://user:pass@example.org", "https://@example.org/", "https://evil.example\\@good.org",
                "https://example.org:0", "https://example.org:", "https://example.org:65536",
                "https://bad-.org", "https://a..org/", "https://example.org./", "https://example",
                "https://example.org/file%2eapk", "https://example.org/bad%3", "https://example.org/%00",
                "https://example.org/%0a", "https://example.org/?q=%0d", "https://example.org/\u202e",
                "https://example.org/\u00a0", "https://example.org/\t", "https://example.org/x y",
                "https://example.org/%E2%80%AE", "https://example.org/\ud800"}) {
            assert BrowserPolicy.parse(url) == null : url;
        }
        StringBuilder url = new StringBuilder("https://example.org/");
        while (url.length() < 2048) url.append('a');
        assert BrowserPolicy.parse(url.toString()) != null;
        assert BrowserPolicy.parse(url.append('a').toString()) == null;
        assert StreamPolicy.pcOrigin(StreamPolicy.parse("https://192.168.1.2:8443/"));
        System.out.println("OK · browser HTTPS policy, redirect rejection, filenames, stream integrity and cancellation");
    }
}
