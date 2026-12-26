package org.zocko.launcher;

import java.io.*;
import java.util.*;
import java.util.zip.*;
import java.nio.file.*;
import java.nio.file.attribute.BasicFileAttributes;

/** One streaming pass over a user-selected package. Bulk data stays off the Java heap. */
final class WinImport {
    static final int MAX_FILES = 100000;
    static final long MAX_BYTES = 256 * GameIO.GIB;
    static final long NATIVE_RESERVE = 1536 * GameIO.MIB;
    private static final long WEB_LIMIT = 256 * GameIO.MIB;
    static final class Result {
        final List<String> programs=new ArrayList<>();
        long size;
        boolean nativeMode, x64;
    }

    private WinImport() {}

    static boolean x64(byte[] b,int n) {
        if(n<64||b[0]!='M'||b[1]!='Z')return false;
        int pos=(b[60]&255)|((b[61]&255)<<8)|((b[62]&255)<<16)|(b[63]<<24);
        return pos>=64 && pos<=n-26 && b[pos]=='P' && b[pos+1]=='E' && b[pos+2]==0 && b[pos+3]==0
            && (b[pos+4]&255)==0x64 && (b[pos+5]&255)==0x86 && (b[pos+23]&32)==0 && b[pos+24]==11 && b[pos+25]==2;
    }

    static boolean clean(File root) {
        Path path=root.toPath();
        try {
            if(Files.notExists(path,LinkOption.NOFOLLOW_LINKS))return true;
            // Do not follow symlinks, in particular Wine's dosdevices.
            Files.walkFileTree(path,new SimpleFileVisitor<Path>(){
                @Override public FileVisitResult visitFile(Path current,BasicFileAttributes attr)throws IOException{
                    Files.delete(current);
                    return FileVisitResult.CONTINUE;
                }
                @Override public FileVisitResult postVisitDirectory(Path current,IOException cause)throws IOException{
                    if(cause!=null)throw cause;
                    Files.delete(current);
                    return FileVisitResult.CONTINUE;
                }
            });
            return true;
        }catch(IOException|RuntimeException error){return false;}
    }

    private static void store(File dest, InputStream input, String name, byte[] buffer,
                              Result result, GameIO.Progress progress) throws IOException {
        boolean exe=name.toLowerCase(Locale.ROOT).endsWith(".exe");
        File parent=dest.getParentFile();
        if(!parent.isDirectory()&&!parent.mkdirs())throw new IOException("Spielordner konnte nicht angelegt werden.");
        long first=result.size;
        try(OutputStream file=new BufferedOutputStream(Files.newOutputStream(dest.toPath(),StandardOpenOption.CREATE_NEW),65536)) {
            for(int n;(n=input.read(buffer))!=-1;) {
                if(n==0||n>MAX_BYTES-result.size)throw new IOException("Spielpaket überschreitet das Speicherlimit.");
                if(result.size==first||result.size/(16*GameIO.MIB)!=(result.size+n)/(16*GameIO.MIB))GameIO.space(parent,n);
                file.write(buffer,0,n);result.size+=n;
                progress.bytes(result.size);
            }
        }
        if(exe) {
            int n=(int)Math.min(buffer.length,result.size-first);
            try(DataInputStream probe=new DataInputStream(new FileInputStream(dest))){probe.readFully(buffer,0,n);}
            boolean x64=x64(buffer,n);
            if(x64||WinPackage.x86(buffer,n)){
                if(result.programs.size()>=256)throw new IOException("Mehr als 256 Programme im Spielpaket.");
                result.x64|=x64;
                result.programs.add(name);
            }
        }
    }

    static Result read(InputStream source,String title,File dir,boolean preferNative,GameIO.Progress progress)throws IOException {
        String suffix=title.toLowerCase(Locale.ROOT);
        if(!WinPackage.path(title)||title.indexOf('/')>=0||(!suffix.endsWith(".zip")&&!suffix.endsWith(".exe")))
            throw new IOException("Bitte eine Windows-EXE oder ZIP auswählen.");
        Result result=new Result();
        byte[] buffer=new byte[256*1024];
        File root=new File(dir,"files");
        if(!root.mkdir())throw new IOException("Kein freier Importordner.");
        Set<String> names=new LinkedHashSet<>(),unique=new HashSet<>();
        if(suffix.endsWith(".zip")){
            try(ZipInputStream zip=new ZipInputStream(new BufferedInputStream(source,buffer.length))){
                for(ZipEntry e;(e=zip.getNextEntry())!=null;){
                    String name=e.getName().replace('\\','/');
                    if(e.isDirectory())name=name.substring(0,name.length()-1);
                    if(unique.size()>=MAX_FILES)throw new IOException("Mehr als 100.000 Dateien und Ordner.");
                    if(!WinPackage.path(name)||!unique.add(name.toLowerCase(Locale.ROOT)))
                        throw new IOException("Ungültiger oder doppelter Dateiname im Paket.");
                    File dest=new File(root,name);
                    if(e.isDirectory()){
                        if(zip.read()!=-1||(!dest.isDirectory()&&!dest.mkdirs()))throw new IOException("Ungültiger ZIP-Ordner.");
                    }else{
                        if(e.getSize()>MAX_BYTES-result.size)throw new IOException("Entpackt sind höchstens 256 GiB möglich.");
                        if(e.getSize()>0)GameIO.space(root,e.getSize());
                        store(dest,zip,name,buffer,result,progress);
                        names.add(name);
                    }
                    zip.closeEntry();
                }
            }
        }else{
            store(new File(root,title),source,title,buffer,result,progress);
            names.add(title);
        }
        if(result.programs.isEmpty())throw new IOException("Keine passende Windows-EXE (x86 oder x64) gefunden.");
        result.nativeMode=preferNative||result.x64||result.size>WEB_LIMIT;
        if(result.nativeMode)GameIO.space(root,NATIVE_RESERVE);
        else {
            // Boxedwine's virtual disk mounts a ZIP. Only tiny, 32-bit imports use that player.
            GameIO.space(root,result.size);
            try(ZipOutputStream zip=new ZipOutputStream(new BufferedOutputStream(new FileOutputStream(new File(dir,"package.zip"))))){
                zip.setLevel(1);
                for(String name:names){
                    zip.putNextEntry(new ZipEntry(name));
                    try(InputStream input=new FileInputStream(new File(root,name))){
                        for(int n;(n=input.read(buffer))!=-1;){progress.bytes(result.size);zip.write(buffer,0,n);}
                    }
                    zip.closeEntry();
                }
            }
            if(!clean(root))throw new IOException("Temporäre Daten konnten nicht entfernt werden.");
        }
        return result;
    }

    static List<String> installed(File cDrive) throws IOException {
        List<String> found=new ArrayList<>();
        final Path root=cDrive.toPath();
        if(!Files.isDirectory(root,LinkOption.NOFOLLOW_LINKS))return found;
        Files.walkFileTree(root,EnumSet.noneOf(FileVisitOption.class),16,new SimpleFileVisitor<Path>(){
            int left=50000;
            @Override public FileVisitResult preVisitDirectory(Path path,BasicFileAttributes a){
                if(--left<=0)return FileVisitResult.TERMINATE;
                if(path.getParent()!=null&&path.getParent().equals(root)&&"windows".equalsIgnoreCase(path.getFileName().toString()))
                    return FileVisitResult.SKIP_SUBTREE;
                return FileVisitResult.CONTINUE;
            }
            @Override public FileVisitResult visitFile(Path path,BasicFileAttributes a)throws IOException{
                if(--left<=0||found.size()>=160)return FileVisitResult.TERMINATE;
                String name=root.relativize(path).toString().replace(File.separatorChar,'/');
                if(a.isRegularFile()&&WinPackage.installed("C:/"+name)&&!path.getFileName().toString().toLowerCase(Locale.ROOT).startsWith("unins")){
                    try(DataInputStream input=new DataInputStream(Files.newInputStream(path,LinkOption.NOFOLLOW_LINKS))){
                        byte[] sample=new byte[(int)Math.min(a.size(),65536)];
                        input.readFully(sample);
                        if(x64(sample,sample.length)||WinPackage.x86(sample,sample.length))found.add("C:/"+name);
                    }catch(IOException ignored){}
                }
                return FileVisitResult.CONTINUE;
            }
        });
        Collections.sort(found,String.CASE_INSENSITIVE_ORDER);
        return found;
    }
}
