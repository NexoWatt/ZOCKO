package org.zocko.launcher;

import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;

/** Host-JVM tests for SAF name matching, picker isolation and thumbnail bounds. */
public class CoverFilesTest {
    public static void main(String[] args) {
        assert CoverFiles.matches("Bär.v2 (DE).z64", "BA\u0308R.v2 (DE).JpEg");
        assert !CoverFiles.matches("Bär.v2 (DE).z64", "Bär.v2 (EU).jpg");
        assert !CoverFiles.matches("a.cue", "a.cue.JPG");
        for (String invalid : new String[]{null, ".private.png", "C:\\b.png", "../b.jpg",
                "b\n.jpg", "file:///b.webp", "b.svg", "b.png.html", ".jpeg", "b"}) {
            assert CoverFiles.imageType(invalid) == null;
            assert !CoverFiles.matches("b.nes", invalid);
        }

        // Two games with one stem can share an image within, never across, directories.
        CoverFiles.Folder nes = new CoverFiles.Folder(), psx = new CoverFiles.Folder();
        Map<String, String> result = new HashMap<>();
        nes.image("sidecar", "a.WeBp", false);
        nes.game("rom1", "A.nes");
        nes.image("nested", "A.png", true);
        psx.game("rom2", "a.cue");
        psx.game("rom3", "a.chd");
        nes.collect(result);
        psx.collect(result);
        assert result.size() == 1 && "sidecar".equals(result.get("rom1"));
        psx.image("other folder", "A.JpG", true);
        psx.collect(result);
        assert "other folder".equals(result.get("rom2"));
        assert "other folder".equals(result.get("rom3"));

        // Order-independent choice, including opaque document IDs containing separators.
        for (int pass = 0; pass < 2; pass++) {
            CoverFiles.Folder folder = new CoverFiles.Folder();
            folder.game("test", "Race.zip");
            if (pass == 0) folder.image("chosen:id/a", "Race.PNG", false);
            folder.image("A", "Race.jpg", false);
            folder.image("B", "Race.webp", false);
            if (pass == 1) folder.image("chosen:id/a", "Race.PNG", false);
            folder.collect(result);
            assert "chosen:id/a".equals(result.get("test"));
        }

        assert CoverFiles.requested(null).isEmpty();
        for (String types : new String[]{"", ".nes,.gba", ".jpg,.zsave", "*/*", "image/svg+xml"})
            assert CoverFiles.requested(new String[]{types}).isEmpty();
        assert CoverFiles.requested(new String[]{"image/PNG,image/jpeg", ".jpg, .webp"})
                .equals(new HashSet<>(Arrays.asList("image/png", "image/jpeg", "image/webp")));
        assert CoverFiles.sample(400, 512) == 1;
        assert CoverFiles.sample(513, 400) == 2;
        assert CoverFiles.sample(4000, 6000) == 16;
        assert CoverFiles.sample(-1, 200) == 0;
        assert CoverFiles.sample(8193, 5) == 0;
        assert CoverFiles.sample(8192, 8192) == 0;
        assert CoverFiles.sample(Integer.MAX_VALUE, Integer.MAX_VALUE) == 0;

        // A full-size game library requires one directory pass, regardless of provider order.
        CoverFiles.Folder full = new CoverFiles.Folder();
        for (int i = 0; i < 2000; i++) full.game("g" + i, "Race " + i + ".smc");
        for (int i = 1999; i >= 0; i--) full.image("i" + i, "Race " + i + ".jpg", true);
        result.clear();
        full.collect(result);
        assert result.size() == 2000 && "i1731".equals(result.get("g1731"));
        System.out.println("OK: 2000 ROMs, folder isolation, image priority, picker types and pixel limits");
    }
}
