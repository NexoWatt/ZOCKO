package org.zocko.launcher;

import java.util.UUID;

/** Run on the JVM with -ea. No Android device or Google account required. */
public final class AndroidAppPolicyTest {
    public static void main(String[] args) {
        String name = "org.example.Game_2";
        String link = "https://play.google.com/store/apps/details?id=" + name;
        assert link.equals(AndroidAppPolicy.details(name, false));
        assert link.equals(AndroidAppPolicy.details(name, true));
        for (String[] service : new String[][]{
                {"media_netflix", "com.netflix.mediaclient", "com.netflix.ninja"},
                {"media_prime", "com.amazon.avod.thirdpartyclient", "com.amazon.amazonvideo.livingroom"},
                {"media_youtube", "com.google.android.youtube", "com.google.android.youtube.tv"},
                {"media_disney", "com.disney.disneyplus", "com.disney.disneyplus"}}) {
            assert service[0].equals(AndroidAppPolicy.service(service[1]));
            assert service[0].equals(AndroidAppPolicy.service(service[2]));
            assert AndroidAppPolicy.details(service[1], false).endsWith("?id=" + service[1]);
            assert AndroidAppPolicy.details(service[1], true).endsWith("?id=" + service[2]);
            assert AndroidAppPolicy.service(service[1] + ".fake") == null;
        }
        for (String invalid : new String[]{null, "", " ", "single", "org..x", "org.3x", "org.x.",
                "org.name\n", "org.name%23", "org.na/me", "org.name?ref=2", "org.name&id=other",
                "org.name#intent", "pkg:org.name", "https://play.google.com", "market://details",
                "org." + new String(new char[252]).replace('\0', 'a')}) {
            assert AndroidAppPolicy.details(invalid, false) == null : invalid;
            assert AndroidAppPolicy.details(invalid, true) == null : invalid;
            assert !AndroidAppPolicy.validId(invalid) : invalid;
        }
        String key = UUID.randomUUID().toString();
        String id = AndroidAppPolicy.id(key, name);
        assert AndroidAppPolicy.validId(id);
        assert !AndroidAppPolicy.validPackage(id);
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
        System.out.println("OK · Play links, opaque app IDs, local labels and streaming categories");
    }
}
