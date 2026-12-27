package org.zocko.launcher;

import java.text.Normalizer;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/** File names only. SAF IDs are opaque and never interpreted as filesystem paths. */
final class CoverFiles {
    private static String stem(String name) {
        if (name == null || name.length() > 512 || name.startsWith(".")
                || name.indexOf('/') >= 0 || name.indexOf('\\') >= 0) return null;
        int dot = name.lastIndexOf('.');
        if (dot <= 0 || dot == name.length() - 1) return null;
        for (int i = 0; i < name.length(); i++) if (Character.isISOControl(name.charAt(i))) return null;
        return Normalizer.normalize(name.substring(0, dot), Normalizer.Form.NFC).toLowerCase(Locale.ROOT);
    }

    private static String mime(String token) {
        switch (token.toLowerCase(Locale.ROOT)) {
            case ".jpg": case ".jpeg": case "image/jpeg": return "image/jpeg";
            case ".png": case "image/png": return "image/png";
            case ".webp": case "image/webp": return "image/webp";
            default: return null;
        }
    }

    static String imageType(String name) {
        if (name == null || name.length() > 512) return null;
        int dot = name.lastIndexOf('.');
        if (dot <= 0) return null;
        String type = mime(name.substring(dot));
        return type != null && stem(name) != null ? type : null;
    }

    static boolean matches(String rom, String image) {
        return imageType(image) != null && stem(image).equals(stem(rom));
    }

    /** Opt in only for explicit image inputs, never a generic ROM/save picker. */
    static Set<String> requested(String[] types) {
        Set<String> out = new LinkedHashSet<>();
        if (types != null) for (String type : types) {
            if (type == null) continue;
            for (String token : type.split(",")) {
                if (token.trim().isEmpty()) continue;
                String value = mime(token.trim());
                if (value == null) return java.util.Collections.emptySet();
                out.add(value);
            }
        }
        return out;
    }

    static int sample(int width, int height) {
        if (width <= 0 || height <= 0 || width > 8192 || height > 8192
                || (long) width * height > 24000000) return 0;
        int sample = 1;
        while (Math.max(width, height) > 512 * sample) sample *= 2;
        return sample;
    }

    /** One per ROM folder. Scan order (including a covers/ subdirectory) is irrelevant. */
    static final class Folder {
        private static final class Image {
            final String doc;
            final int rank;
            Image(String doc, int rank) {
                this.doc = doc;
                this.rank = rank;
            }
        }

        private final Map<String, String> games = new HashMap<>();
        private final Map<String, Image> images = new HashMap<>();

        void game(String id, String filename) {
            String key = stem(filename);
            if (key != null) games.put(id, key);
        }

        void image(String doc, String filename, boolean nested) {
            String type = imageType(filename);
            if (type == null) return;
            // Direct siblings first, then covers/. Within each, PNG, JPEG, WebP.
            int rank = (nested ? 3 : 0) + ("image/png".equals(type) ? 0 : "image/jpeg".equals(type) ? 1 : 2);
            String key = stem(filename);
            Image prior = images.get(key);
            if (prior == null || rank < prior.rank || (rank == prior.rank && doc.compareTo(prior.doc) < 0))
                images.put(key, new Image(doc, rank));
        }

        void collect(Map<String, String> out) {
            for (Map.Entry<String, String> row : games.entrySet()) {
                Image candidate = images.get(row.getValue());
                if (candidate != null) out.put(row.getKey(), candidate.doc);
            }
        }
    }
}
