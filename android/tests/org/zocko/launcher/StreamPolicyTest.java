package org.zocko.launcher;

import java.net.URI;

public final class StreamPolicyTest {
    public static void main(String[] args) {
        URI pc=StreamPolicy.parse("https://pc.example.org:8443/");
        assert StreamPolicy.pcOrigin(pc);
        assert StreamPolicy.sameOrigin(pc,StreamPolicy.parse("https://pc.example.org:8443/session?id=2"));
        assert !StreamPolicy.sameOrigin(pc,StreamPolicy.parse("https://pc.example.org/"));
        assert !StreamPolicy.sameOrigin(pc,StreamPolicy.parse("https://other.example.org:8443/"));
        assert !StreamPolicy.pcOrigin(StreamPolicy.parse("https://pc.example.org/?token=foo"));
        assert !StreamPolicy.pcOrigin(StreamPolicy.parse("https://pc.example.org/private"));
        for(String url:new String[]{null,"","https://u:pass@pc.example.org/","https://evil.org/test.APK?file",
                "https://example.org/a%2eapk","file:///etc","intent://launch","https://example.org:0/",
                "javascript:alert(1)","https://appassets.androidplatform.net/","https://play.google.com/apps",
                "http://example.org","https://localhost/","https://127.0.0.1/","https://evil.org\\@ok.test/"}) {
            assert StreamPolicy.parse(url)==null:url;
        }
        assert StreamPolicy.parse("https://play.xbox.com/de-de/products/test")!=null;
        URI luna = StreamPolicy.parse("https://luna.amazon.de/");
        URI xbox = StreamPolicy.parse("https://www.xbox.com/de-DE/play");
        URI title = StreamPolicy.parse("https://play.xbox.com/de-de/products/test/game");
        for (String url : new String[]{"https://luna.amazon.de/", "https://LUNA.amazon.com:443/game/id",
                "https://luna.amazon.de/detail/title?ref=home", "https://luna.amazon.de/play/session"}) {
            assert StreamPolicy.fullscreen("Cloud", luna, StreamPolicy.parse(url)) : url;
        }
        assert StreamPolicy.fullscreen("Cloud", xbox, title);
        assert StreamPolicy.fullscreen("Stream", title, title);
        assert StreamPolicy.fullscreen("Stream", title, StreamPolicy.parse("https://www.xbox.com/play/launch/id"));
        for (String url : new String[]{"https://play.geforcenow.com/", "https://pc.shadow.tech/",
                "https://cloud.boosteroid.com/"}) {
            URI origin = StreamPolicy.parse(url);
            assert StreamPolicy.fullscreen("Cloud", origin, origin) : url;
            assert !StreamPolicy.fullscreen("Cloud", origin, luna) : url;
        }
        for (String kind : new String[]{null, "", "Remote", "Katalog", "Plattform", "cloud"}) {
            assert !StreamPolicy.fullscreen(kind, luna, luna) : kind;
        }
        for (String url : new String[]{null, "http://luna.amazon.de/", "https://luna.amazon.de:8443/",
                "https://luna.amazon.de.evil.test/", "https://sub.luna.amazon.de/", "https://www.amazon.de/ap/signin",
                "https://luna.amazon.de/account", "https://luna.amazon.de/unknown", "https://luna.amazon.de/home/%6cogin",
                "https://luna.amazon.com/?code=foo", "https://luna.amazon.de/game/#/sign-in",
                "https://luna.amazon.de/launch/login", "https://luna.amazon.de/home/../settings",
                "https://www.antstream.com/download", "https://play.xbox.com/login", "https://www.xbox.com/remoteplay",
                "https://www.xbox.com/de-de/play/account", "https://play.xbox.com/de-de/products/id?redirect=home"}) {
            URI blocked = StreamPolicy.parse(url);
            assert !StreamPolicy.fullscreen("Cloud", luna, blocked) : url;
            assert !StreamPolicy.fullscreen("Stream", title, blocked) : url;
            assert !StreamPolicy.fullscreen("Cloud", blocked, blocked) : url;
        }
        System.out.println("OK · HTTPS streaming URLs and origin isolation");
    }
}
