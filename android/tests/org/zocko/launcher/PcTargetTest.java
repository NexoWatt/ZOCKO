package org.zocko.launcher;

public final class PcTargetTest {
    public static void main(String[] args) {
        for (String store : new String[]{"STEAM","GOG","EPIC","AMAZON","CUSTOM_GAME"}) {
            String id = "gn:" + store + ":2147483647";
            assert PcTarget.appId(id) == Integer.MAX_VALUE;
            assert PcTarget.source(id).equals(store);
        }
        for (String bad : new String[]{null, "", "pin:xyz", "gn:STEAM:0", "gn:STEAM:-2", "gn:STEAM:01",
                "gn:STEAM:2147483648", "gn:STEAM:500\n", "gn:STEAM:500:exec", "gn:STEAM:2.2",
                "gn:gog:52", "gn:URL:9", "gn:EPIC://host", "gn:STEAM:5?exe=foo", "gn:STEAM:1/../../2"}) {
            assert PcTarget.appId(bad) == 0;
            assert PcTarget.source(bad) == null;
        }
        String[] arm = {"armeabi-v7a"}, both = {"arm64-v8a", "armeabi-v7a"}, x64 = {"x86_64"};
        assert PcTarget.supports("gamenative", arm) && !PcTarget.supports("winlator", arm);
        assert !PcTarget.supports("other", both);
        for (String runtime : new String[]{"winlator","gamenative"}) {
            assert PcTarget.supports(runtime, both);
            assert !PcTarget.supports(runtime, x64);
            assert !PcTarget.supports(runtime, null);
        }
        System.out.println("OK · Android PC game identifiers and official ABI sets");
    }
}
