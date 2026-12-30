package org.zocko.launcher;

import java.util.UUID;

/** Run on the JVM with -ea. No Android device required. */
public final class AndroidAppPolicyTest {
    public static void main(String[] args) {
        String name = "org.example.Game_2";
        for (String local : new String[]{name, "org.openttd.sdl", "com.unciv.app",
                "org.dolphinemu.dolphinemu", "com.retroarch", "org.mupen64plusae.v3.fzurita",
                "com.playstation.remoteplay", "com.microsoft.xboxone.smartglass"}) {
            assert AndroidAppPolicy.allowedPackage(local) : local;
        }
        for (String[] service : new String[][]{
                {"media_netflix", "com.netflix.mediaclient", "com.netflix.ninja"},
                {"media_prime", "com.amazon.avod.thirdpartyclient", "com.amazon.amazonvideo.livingroom"},
                {"media_youtube", "com.google.android.youtube", "com.google.android.youtube.tv"},
                {"media_disney", "com.disney.disneyplus", "com.disney.disneyplus"}}) {
            assert service[0].equals(AndroidAppPolicy.service(service[1]));
            assert service[0].equals(AndroidAppPolicy.service(service[2]));
            assert AndroidAppPolicy.allowedPackage(service[1]);
            assert AndroidAppPolicy.allowedPackage(service[2]);
            assert AndroidAppPolicy.service(service[1] + ".fake") == null;
        }
        for (String invalid : new String[]{null, "", " ", "single", "org..x", "org.3x", "org.x.",
                "org.name\n", "org.name%23", "org.na/me", "org.name?ref=2", "org.name&id=other",
                "org.name#intent", "pkg:org.name", "https://example.org", "market://details",
                "com.android.vending", "com.google.android.play.games", "com.google.android.gms",
                "com.google.android.gsf", "com.nintendo.znca", "com.nintendo.zara", "com.Nintendo.znca",
                "org." + new String(new char[252]).replace('\0', 'a')}) {
            assert !AndroidAppPolicy.allowedPackage(invalid) : invalid;
            assert !AndroidAppPolicy.validId(invalid) : invalid;
        }
        String key = UUID.randomUUID().toString();
        String id = AndroidAppPolicy.id(key, name);
        assert AndroidAppPolicy.validId(id);
        assert !AndroidAppPolicy.allowedPackage(id);
        assert !AndroidAppPolicy.validId(name);
        assert !AndroidAppPolicy.validId(id + " ");
        assert !AndroidAppPolicy.validId(id.replace("-", "_"));
        assert AndroidAppPolicy.id(key, name).equals(id);
        assert !AndroidAppPolicy.id(key, "org.example.other").equals(id);
        assert !AndroidAppPolicy.id(UUID.randomUUID().toString(), name).equals(id);
        assert AndroidAppPolicy.label(null, name).equals("Android-App");
        assert AndroidAppPolicy.label(name, name).equals("Android-App");
        assert AndroidAppPolicy.label("A\nB\u202eC", name).equals("A B C");
        String prefix = new String(new char[119]).replace('\0', 'A');
        assert AndroidAppPolicy.label(prefix + "🎮Z", name).equals(prefix + "🎮");
        assert AndroidAppPolicy.streaming("com.netflix.ninja");
        assert AndroidAppPolicy.streaming("com.valvesoftware.steamlink");
        assert !AndroidAppPolicy.streaming("com.netflix.ninja.fake");
        System.out.println("OK · local app filters, opaque app IDs, labels and streaming categories");
    }
}
