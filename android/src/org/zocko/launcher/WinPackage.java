package org.zocko.launcher;

import java.io.*;
import java.util.*;
import java.util.zip.*;

/** Validates and stages untrusted data only. No path in the archive is ever a host path. */
final class WinPackage {
    static final int LIMIT = 128 * 1024 * 1024;
    private static final int MAX_BYTES = 256 * 1024 * 1024;
    private static final int MAX_FILES = 6000;

    static boolean path(String name) {
        if (name == null || name.length() > 495 || name.isEmpty()) return false;
        for (String part : name.split("/", -1)) {
            if (part.isEmpty() || part.length()>240 || part.endsWith(".") || part.endsWith(" ")) return false;
            for (int i=0;i<part.length();i++) {
                char c = part.charAt(i);
                if (c<32 || c==127 || "<>:\"\\|?*".indexOf(c)>=0) return false;
            }
        }
        return true;
    }

    static boolean installed(String exe) {
        return exe != null && exe.startsWith("C:/") && path(exe.substring(3))
                && exe.toLowerCase(Locale.ROOT).endsWith(".exe");
    }

    // Only Windows x86 PE32 applications are offered as launch choices.
    static boolean x86(byte[] b, int n) {
        if (n<64 || b[0]!='M' || b[1]!='Z') return false;
        int p = (b[60]&255) | ((b[61]&255)<<8) | ((b[62]&255)<<16) | (b[63]<<24);
        return p>=64 && p<=n-26 && b[p]=='P' && b[p+1]=='E' && b[p+2]==0 && b[p+3]==0
            && b[p+4]==0x4c && b[p+5]==1 && (b[p+23]&32)==0 && b[p+24]==11 && b[p+25]==1;
    }

    static List<String> pack(InputStream source, String title, File folder) throws IOException {
        boolean zip=title.toLowerCase(Locale.ROOT).endsWith(".zip");
        if (!path(title)||title.indexOf('/')>=0||(!zip&&!title.toLowerCase(Locale.ROOT).endsWith(".exe")))
            throw new IOException("Bitte eine Windows-EXE oder ZIP auswählen.");
        byte[] buf = new byte[65536], head = new byte[65536];
        File raw = new File(folder,"source.tmp"), dest = new File(folder,"package.zip");
        int bytes=0;
        try (OutputStream out=new BufferedOutputStream(new FileOutputStream(raw))) {
            for(int n;(n=source.read(buf))!=-1;) {
                if(n==0||n>LIMIT-bytes)throw new IOException("Datei zu groß. Maximal 128 MiB.");
                out.write(buf,0,n);bytes+=n;
            }
        }
        Set<String> seen = new HashSet<>();
        List<String> exes = new ArrayList<>();
        long unpacked = 0;
        try (ZipFile in=zip ? new ZipFile(raw) : null;
             ZipOutputStream out=new ZipOutputStream(new BufferedOutputStream(new FileOutputStream(dest)))) {
            out.setLevel(1);
            Enumeration<? extends ZipEntry> files=zip ? in.entries() : Collections.enumeration(
                    Collections.singletonList(new ZipEntry(title)));
            int count=0;
            while(files.hasMoreElements()){
                ZipEntry item=files.nextElement();
                if(++count>MAX_FILES)throw new IOException("Zu viele Dateien im Archiv.");
                String name=item.getName().replace('\\','/');
                if (item.isDirectory()) name=name.substring(0,name.length()-1);
                if(!path(name)||!seen.add(name.toLowerCase(Locale.ROOT)))throw new IOException("Ungültiger oder doppelter Dateiname.");
                if(item.isDirectory()) { out.putNextEntry(new ZipEntry(name+"/"));out.closeEntry();continue; }
                if(item.getSize()>MAX_BYTES-unpacked)throw new IOException("Entpackt sind höchstens 256 MiB möglich.");
                out.putNextEntry(new ZipEntry(name));
                int pos=0;
                CRC32 crc=new CRC32();
                try(InputStream f=zip ? in.getInputStream(item) : new FileInputStream(raw)){
                    for(int n;(n=f.read(buf))!=-1;){
                        if(n==0||n>MAX_BYTES-unpacked)throw new IOException("Ungültige Archivgröße.");
                        unpacked+=n;
                        int k=Math.min(n,head.length-pos);
                        System.arraycopy(buf,0,head,pos,k);pos+=k;
                        crc.update(buf,0,n);
                        out.write(buf,0,n);
                    }
                }
                if(zip&&item.getCrc()!=crc.getValue())throw new IOException("Prüfsumme der ZIP-Datei stimmt nicht.");
                out.closeEntry();
                if(name.toLowerCase(Locale.ROOT).endsWith(".exe")&&x86(head,pos)){
                    if(exes.size()>=160)throw new IOException("Zu viele Programme im Archiv.");
                    exes.add(name);
                }
            }
        }
        if(!raw.delete())throw new IOException("Temporäre Datei konnte nicht entfernt werden.");
        if(exes.isEmpty())throw new IOException("Keine 32-Bit-Windows-EXE gefunden. Windows x64 wird nicht unterstützt.");
        if(dest.length()>LIMIT)throw new IOException("Das lokale Paket übersteigt 128 MiB.");
        return exes;
    }
}
