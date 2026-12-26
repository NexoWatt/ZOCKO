package org.zocko.launcher;

import java.util.*;

/** Windows path and PE32 validation for the local importers. */
final class WinPackage {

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

}
