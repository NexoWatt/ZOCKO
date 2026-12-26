package org.zocko.launcher;

import android.content.Context;
import android.system.Os;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.TimeUnit;
import java.util.zip.*;

/** Runs only the APK's own ARM64 Box64 from nativeLibraryDir. No shell, package installer or shared storage. */
final class Wine64 {
    final Context context;
    final File root, prefix, source, wine, nativeDir, sockets;
    private final String exe;
    private final HashMap<String,String> env = new HashMap<>();
    private volatile Process guest;
    private volatile boolean stopping;
    private volatile boolean lockedDrives;
    private File working;
    private final Object launchLock = new Object();

    Wine64(Context context, String id, String path, String exe) throws IOException {
        this.context = context;
        if (!WinLibrary.id(id) || exe == null || path == null) throw new IOException();
        File files=context.getFilesDir().getCanonicalFile();
        root = new File(files, "w64/" + id);
        prefix = new File(root, "p");
        // Keep X11, ALSA, SHM and Wine socket filenames under sun_path[108].
        sockets = new File(context.getCacheDir().getCanonicalFile(), "w" + id.substring(0, 12));
        if ((sockets.getPath()+"/tmp/.sysvshm/SM0").getBytes(StandardCharsets.UTF_8).length>=108)
            throw new IOException();
        wine = new File(files, "proton-11-r1");
        source = new File(files, "windows/"+id+"/files");
        if (!source.equals(new File(path).getCanonicalFile()) || !source.isDirectory() ||
            !source.getAbsolutePath().equals(source.getCanonicalPath())) throw new IOException();
        nativeDir = new File(context.getApplicationInfo().nativeLibraryDir);
        this.exe = exe;
    }

    private InputStream asset(String name) throws IOException {
        return context.getAssets().open("win64/" + name);
    }

    private static void mkdir(File dir) throws IOException {
        if (!dir.isDirectory() && !dir.mkdirs()) throw new IOException();
        if (!dir.getAbsolutePath().equals(dir.getCanonicalPath())) throw new IOException();
    }

    private void copy(InputStream src, File dest) throws IOException {
        if (Files.isSymbolicLink(dest.toPath())) throw new IOException();
        byte[] buf = new byte[65536];
        try (OutputStream out = new FileOutputStream(dest)) {
            for (int n; (n=src.read(buf))!=-1;) {
                if (stopping) throw new InterruptedIOException();
                out.write(buf,0,n);
            }
        }
    }

    private static void link(String path, File dest) throws Exception {
        mkdir(dest.getParentFile());
        Files.deleteIfExists(dest.toPath());
        Os.symlink(path, dest.getPath());
    }

    private void unpack(String name, File dir) throws Exception {
        mkdir(dir);
        String base = dir.getCanonicalPath() + "/";
        try (ZipInputStream zip = new ZipInputStream(new BufferedInputStream(asset(name)))) {
            for (ZipEntry file; (file=zip.getNextEntry())!=null;) {
                File dest = new File(dir,file.getName());
                if (!dest.getCanonicalPath().startsWith(base) || Files.isSymbolicLink(dest.toPath()))
                    throw new IOException();
                if (file.isDirectory()) mkdir(dest);
                else {
                    mkdir(dest.getParentFile());
                    copy(zip,dest);
                }
            }
        }
    }

    private void systemFiles(File p, String arch, String folder) throws Exception {
        File dir = new File(p,"drive_c/windows/"+folder);
        mkdir(dir);
        File[] files = new File(wine,"lib/wine/"+arch+"-windows").listFiles();
        if (files==null) throw new IOException();
        for (File file : files) {
            if (stopping) throw new InterruptedIOException();
            File dest = new File(dir,file.getName());
            if (!file.isFile() || dest.exists()) continue;
            // Keep each prefix's files independent of the shared runtime.
            try (InputStream input = new FileInputStream(file)) { copy(input,dest); }
        }
    }

    void prepare() throws Exception {
        mkdir(root);
        if (!wine.exists()) {
            File tmp = new File(wine.getParentFile(), "proton-11-r1.new");
            unpack("wine.zip",tmp);
            for (String bin : new String[]{"wine", "wine64", "wine-preloader"}) {
                File file = new File(tmp,"lib/wine/x86_64-unix/"+bin);
                if (!file.setExecutable(true,true)) throw new IOException();
                link("../lib/wine/x86_64-unix/"+bin, new File(tmp,"bin/"+bin));
            }
            if (!new File(tmp,"bin/wineserver").setExecutable(true,true) || !tmp.renameTo(wine))
                throw new IOException();
        }
        if (!prefix.exists()) {
            File tmp = new File(root, "initializing");
            unpack("prefix.zip",tmp);
            systemFiles(tmp,"x86_64","system32");
            systemFiles(tmp,"i386","syswow64");
            if (!tmp.renameTo(prefix)) throw new IOException();
        }
        File devices = new File(prefix,"dosdevices");
        mkdir(new File(prefix,"drive_c"));
        mkdir(devices);
        synchronized (launchLock) {
            if(stopping) throw new InterruptedIOException();
            Os.chmod(devices.getPath(),0700);
            File[] drives = devices.listFiles();
            if (drives==null) throw new IOException();
            for (File drive : drives) Files.delete(drive.toPath());
            link("../drive_c",new File(devices,"c:"));
            link(source.getAbsolutePath(),new File(devices,"d:"));
            Os.chmod(devices.getPath(),0555);
            lockedDrives=true;
        }

        File libs = new File(root,"lib");
        try (BufferedReader input = new BufferedReader(new InputStreamReader(asset("libs.txt"),StandardCharsets.UTF_8))) {
            for (String line; (line=input.readLine())!=null;) {
                int i = line.indexOf('=');
                File so = new File(nativeDir,line.substring(i+1));
                if (!so.isFile()) throw new IOException();
                link(so.getPath(),new File(libs,line.substring(0,i)));
            }
        }
        try (InputStream in=asset("alsa.conf")) { copy(in,new File(root,"alsa.conf")); }
        mkdir(new File(sockets,"tmp/shm"));
        mkdir(new File(root,"font-cache"));
        String fonts = "<fontconfig><dir>/system/fonts</dir><dir>"+wine+"/share/wine/fonts</dir>"+
                       "<cachedir>"+root+"/font-cache</cachedir></fontconfig>";
        Files.write(new File(root,"fonts.conf").toPath(),fonts.getBytes(StandardCharsets.UTF_8));
        env.put("HOME",root.getPath());
        env.put("USER","x");
        env.put("LANG","C.UTF-8");
        env.put("TMPDIR",sockets+"/tmp");
        env.put("PATH",wine+"/bin:"+nativeDir);
        env.put("LD_LIBRARY_PATH",libs+":/system/lib64");
        env.put("DISPLAY",":0");
        env.put("ANDROID_SYSVSHM_SERVER",sockets+"/tmp/.sysvshm/SM0");
        env.put("ANDROID_ALSA_SERVER",sockets+"/tmp/.sound/AS0");
        env.put("ALSA_CONFIG_PATH",root+"/alsa.conf");
        env.put("ALSA_PLUGIN_DIR",libs+"/alsa-lib");
        env.put("FONTCONFIG_FILE",root+"/fonts.conf");
        env.put("FONTCONFIG_PATH",root.getPath());
        env.put("WINEPREFIX",prefix.getPath());
        env.put("WINESERVER",wine+"/bin/wineserver");
        env.put("WINELOADER",wine+"/bin/wine");
        env.put("WINELOADERNOEXEC","1");
        env.put("WINEDLLOVERRIDES","mscoree,mshtml=");
        env.put("WINEDEBUG","-all");
        env.put("PROTON_NO_NTSYNC","1");
        env.put("BOX64_DYNAREC","1");
        env.put("BOX64_X11GLX","1");
        env.put("BOX64_NOBANNER","1");
        working=source;
    }

    private Process start(String... command) throws IOException {
        ArrayList<String> args = new ArrayList<>();
        args.add(new File(nativeDir,"libbox64.so").getPath());
        Collections.addAll(args,command);
        ProcessBuilder pb = new ProcessBuilder(args).directory(working).redirectErrorStream(true);
        pb.environment().clear();
        pb.environment().putAll(env);
        return pb.start();
    }

    int run() throws Exception {
        ArrayList<String> args = new ArrayList<>();
        args.add(wine+"/bin/wine");
        args.add("explorer.exe");
        args.add("/desktop=ZOCKO,960x540");
        if (!exe.isEmpty()) {
            boolean c = exe.startsWith("C:/");
            String relative = c ? exe.substring(3) : exe;
            if (!WinPackage.path(relative) || !relative.toLowerCase(Locale.ROOT).endsWith(".exe")) throw new IOException();
            File base = c ? new File(prefix,"drive_c") : source;
            File file = new File(base,relative);
            if (!file.isFile() || !file.getCanonicalPath().startsWith(base.getCanonicalPath()+"/")) throw new IOException();
            working=file.getParentFile();
            args.add((c?"C:":"D:")+"\\"+relative.replace('/','\\'));
        }
        synchronized (launchLock) {
            if (stopping) return -1;
            guest=start(args.toArray(new String[0]));
        }
        // Never log arbitrary guest output, account data or imported names.
        Process child=guest;
        Thread drain=new Thread(()->{
            try (InputStream in=child.getInputStream()) {
                byte[] buffer=new byte[4096];
                while (in.read(buffer)!=-1) {}
            } catch (IOException ignored) {}
        },"WineOutput");
        drain.setDaemon(true);
        drain.start();
        return child.waitFor();
    }

    void close() {
        synchronized (launchLock) {
            stopping=true;
        }
        try {
            if (guest==null) return;
            // Wine's -k is scoped to the current WINEPREFIX. Never terminate unrelated games.
            Process shutdown=start(wine+"/bin/wineserver","-k");
            if (!shutdown.waitFor(3,TimeUnit.SECONDS)) shutdown.destroyForcibly();
            if (!guest.waitFor(1,TimeUnit.SECONDS)) guest.destroyForcibly();
        } catch (Exception failed) { guest.destroy(); }
        finally {
            File dir=new File(prefix,"dosdevices");
            try {
                if (lockedDrives && dir.getAbsolutePath().equals(dir.getCanonicalPath()))
                    Os.chmod(dir.getPath(),0700);
            } catch (Exception ignored) {}
        }
    }
}
