package org.zocko.launcher;

import java.io.*;
import java.util.Locale;
import java.nio.charset.StandardCharsets;
import java.security.*;

/** Large content is never transported through the JavaScript interface. */
final class GameIO {
    static final long MIB = 1024L * 1024L;
    static final long GIB = 1024L * MIB;
    static final long MARGIN = 256 * MIB;
    private GameIO() {}

    interface Progress { void bytes(long n) throws IOException; }

    static String key(String id) {
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256").digest(id.getBytes(StandardCharsets.UTF_8));
            StringBuilder name = new StringBuilder(64);
            for (byte b : digest) name.append(String.format(Locale.ROOT,"%02x",b&255));
            return name.toString();
        } catch(NoSuchAlgorithmException e){ throw new AssertionError(e); }
    }

    static long limit(String system, String ext) {
        switch (system + "/" + ext) {
            case "n64/n64": case "n64/v64": case "n64/z64": return 128*MIB;
            case "psx/exe": case "ps2/elf": return 64*MIB;
            case "psx/chd": case "psx/bin": case "psx/iso": case "psx/pbp": return 2*GIB;
            case "ps2/iso": case "ps2/isz": case "ps2/cso": case "ps2/chd": return 12*GIB;
            default: return 0;
        }
    }

    static void space(File dir, long size) throws IOException {
        if (dir.getUsableSpace() - MARGIN < size) throw new IOException("Zu wenig freier Speicher für die lokale Kopie.");
    }

    static boolean header(String system, String ext, byte[] head, int n) {
        if (n<16) return false;
        int word=(head[0]<<24)|((head[1]&255)<<16)|((head[2]&255)<<8)|(head[3]&255);
        if ("n64".equals(system)) return word==0x80371240||word==0x37804012||word==0x40123780;
        switch (ext) {
            case "exe": return "PS-X EXE".equals(new String(head,0,8,StandardCharsets.US_ASCII));
            case "elf": return n>=20 && word==0x7f454c46 && head[4]==1 && head[5]==1 && head[18]==8 && head[19]==0;
            case "chd": return "MComprHD".equals(new String(head,0,8,StandardCharsets.US_ASCII));
            case "pbp": return word==0x00504250;
            case "isz": return word==0x49735a21;
            case "cso": return word==0x4349534f;
            case "iso": case "bin": return true; // Raw sectors may have a system-specific preamble.
            default: return false;
        }
    }

    static void stage(InputStream in, File destination, String system, String ext, long size, Progress progress) throws IOException {
        long max=limit(system,ext);
        if(max==0 || size>max || size==0) throw new IOException("Dateigröße oder Format passt nicht zur Konsole.");
        File dir=destination.getParentFile();
        if (!dir.isDirectory()&&!dir.mkdirs()) throw new IOException("Spieleordner nicht verfügbar.");
        space(dir,Math.max(0,size));
        File part=File.createTempFile("game-",".part",dir);
        try {
            byte[] chunk=new byte[256*1024], start=new byte[64];
            long total=0;
            try(FileOutputStream file=new FileOutputStream(part)) {
                for(int n;(n=in.read(chunk))!=-1;) {
                    if (n==0 || n>max-total) throw new IOException("Die Spieldatei ist zu groß oder unlesbar.");
                    if (total<start.length) System.arraycopy(chunk,0,start,(int)total,Math.min(n,start.length-(int)total));
                    if ((total>>24)!=((total+n)>>24)) space(dir,n);
                    total+=n;
                    progress.bytes(total);
                    file.write(chunk,0,n);
                }
            }
            if ((size>=0&&size!=total)||total<64||!header(system,ext,start,start.length)) throw new IOException("Ungültige oder unvollständige Spieldatei.");
            if (!part.renameTo(destination)) throw new IOException("Kopie konnte nicht abgeschlossen werden.");
        } finally { part.delete(); }
    }
}
