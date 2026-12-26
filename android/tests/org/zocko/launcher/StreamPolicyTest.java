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
        System.out.println("OK · HTTPS streaming URLs and origin isolation");
    }
}
