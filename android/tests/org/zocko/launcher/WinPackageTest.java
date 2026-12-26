package org.zocko.launcher;

import java.io.*;
import java.util.*;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.zip.*;

public final class WinPackageTest {
    private static File dir;
    private static byte[] header(boolean x64){
        byte[] d=new byte[512];
        d[0]='M';d[1]='Z';d[60]=64;d[64]='P';d[65]='E';d[68]=76;d[69]=1;
        d[86]=2;d[88]=11;d[89]=1;
        if(x64){d[68]=100;d[69]=(byte)134;d[89]=2;}
        return d;
    }
    private static byte[] zip(int mib,String...names) throws IOException {
        ByteArrayOutputStream buffer=new ByteArrayOutputStream();
        try(ZipOutputStream writer=new ZipOutputStream(buffer)){
            for(String name:names){
                writer.putNextEntry(new ZipEntry(name));
                writer.write(header(name.contains("64")));
                writer.closeEntry();
            }
            if(mib>0) {
                writer.putNextEntry(new ZipEntry("Game/data.dat"));
                byte[] zero=new byte[1024*1024];
                for(int i=0;i<mib;i++)writer.write(zero);
                writer.closeEntry();
            }
        }
        return buffer.toByteArray();
    }
    private static WinImport.Result pack(byte[] b,String name)throws IOException{
        File dst=Files.createTempDirectory(dir.toPath(),"import").toFile();
        return WinImport.read(new ByteArrayInputStream(b),name,dst,false,n->{});
    }
    private static void reject(byte[] data,String name){
        try {pack(data,name);throw new AssertionError("Unexpected import "+name);}
        catch(IOException expected) { }
    }
    public static void main(String[] args)throws Exception{
        dir=Files.createTempDirectory("zockowin").toFile();
        try{
            WinImport.Result small=pack(header(false),"SETUP.EXE");
            assert !small.nativeMode&&small.programs.equals(Arrays.asList("SETUP.EXE"));
            WinImport.Result mixed=pack(zip(0,"Game/install.exe","Game/data.dat","start64.EXE"),"game.zip");
            assert mixed.programs.equals(Arrays.asList("Game/install.exe","start64.EXE"));
            assert mixed.nativeMode&&mixed.x64;
            WinImport.Result single=pack(header(true),"Game.exe");
            assert single.x64&&single.nativeMode;
            byte[] dll=header(true);dll[87]=32;reject(dll,"Game.exe");
            byte[] arm=header(false);arm[68]=(byte)0x64;arm[69]=(byte)0xaa;reject(arm,"Game.exe");
            reject(new byte[]{77,90},"game.exe");
            reject(header(false),"game.apk");reject(zip(0,"data.bin"),"game.zip");
            reject(zip(0,"aaa.exe","AAA.exe"),"duplicate.zip");
            reject(zip(0,"setup.exe","../escape"),"invalid.zip");
            reject(zip(0,"game.exe","sub\\..\\escape"),"invalid.zip");
            reject(zip(0,"game.exe","D:/root"),"invalid.zip");
            byte[] corrupt=zip(0,"play.exe");corrupt[40]^=1;
            reject(corrupt,"corrupt.zip");
            assert WinPackage.installed("C:/Program Files/Game/Game.exe");
            assert !WinPackage.installed("C:/../test.exe")&&!WinPackage.installed("D:/Game.exe");
            System.out.println("OK · Win32 and Win64, mixed setup, ZIP, DLL, paths, duplicates and integrity");
            File disk=new File(dir,"C");disk.mkdir();
            Files.write(new File(disk,"launch.exe").toPath(),header(true));
            Files.createSymbolicLink(new File(disk,"outside").toPath(),dir.toPath());
            assert WinImport.installed(disk).equals(Collections.singletonList("C:/launch.exe"));
            assert WinImport.clean(disk)&&dir.exists();
            WinImport.Result large=pack(zip(300,"Game/setup.exe"),"large.zip");
            assert large.size==300L*1024*1024+512 && large.nativeMode && !large.x64;
            System.out.println("OK · 300 MiB streamed to disk with a 48 MiB Java heap; no symlinks followed");
            for(String name:args){
                File folder=Files.createTempDirectory(dir.toPath(),"hardware").toFile();
                try(InputStream input=new FileInputStream(name)){
                    WinImport.Result actual=WinImport.read(input,new File(name).getName(),folder,false,n->{});
                    assert actual.x64==name.contains("Win64")&&actual.programs.size()==2;
                    System.out.println("OK · actual test package "+actual.programs);
                }
            }
        }finally{WinImport.clean(dir);}
    }
}
