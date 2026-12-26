package org.zocko.launcher;

import java.io.*;
import java.util.*;
import java.nio.file.Files;
import java.util.zip.*;

public final class WinPackageTest {
    private static File dir;
    private static byte[] header(){
        byte[] d=new byte[512];
        d[0]='M';d[1]='Z';d[60]=64;d[64]='P';d[65]='E';d[68]=76;d[69]=1;
        d[86]=2;d[88]=11;d[89]=1;
        return d;
    }
    private static byte[] zip(String... names) throws IOException {
        ByteArrayOutputStream buffer=new ByteArrayOutputStream();
        try(ZipOutputStream writer=new ZipOutputStream(buffer)){
            for(String name:names){
                writer.putNextEntry(new ZipEntry(name));
                writer.write(header());
                writer.closeEntry();
            }
        }
        return buffer.toByteArray();
    }
    private static List<String> pack(byte[] b,String name)throws IOException{
        return WinPackage.pack(new ByteArrayInputStream(b),name,dir);
    }
    private static void reject(byte[] data,String name){
        try {pack(data,name);throw new AssertionError("Unexpected import "+name);}
        catch(IOException expected) { }
    }
    public static void main(String[] args)throws Exception{
        dir=Files.createTempDirectory("zockowin").toFile();
        try{
            assert pack(header(),"SETUP.EXE").equals(Arrays.asList("SETUP.EXE"));
            assert pack(zip("Game/install.exe","Game/data.dat","start.EXE"),"game.zip")
                .equals(Arrays.asList("Game/install.exe","start.EXE"));
            try(ZipFile out=new ZipFile(new File(dir,"package.zip"))){
                assert out.size()==3 && out.getEntry("Game/data.dat").getSize()==512;
            }
            byte[] x64=header();x64[68]=100;x64[69]=(byte)134;reject(x64,"Game.exe");
            byte[] dll=header();dll[87]=32;reject(dll,"Game.exe");
            reject(new byte[]{77,90},"game.exe");
            reject(header(),"game.apk");reject(zip("data.bin"),"game.zip");
            reject(zip("aaa.exe","AAA.exe"),"duplicate.zip");
            reject(zip("setup.exe","../escape"),"invalid.zip");
            reject(zip("game.exe","sub\\..\\escape"),"invalid.zip");
            reject(zip("game.exe","D:/root"),"invalid.zip");
            byte[] corrupt=zip("play.exe");
            for(int i=0;i<corrupt.length-17;i++)if(corrupt[i]==80&&corrupt[i+1]==75&&corrupt[i+2]==1&&corrupt[i+3]==2){
                corrupt[i+16]^=1;break;
            }
            reject(corrupt,"corrupt.zip");
            assert WinPackage.installed("C:/Program Files/Game/Game.exe");
            assert !WinPackage.installed("C:/../test.exe")&&!WinPackage.installed("D:/Game.exe");
            System.out.println("OK · Win32 EXE, ZIP, x64, DLL, paths, duplicates and integrity");
        }finally{for(File f:Objects.requireNonNull(dir.listFiles())) f.delete();dir.delete();}
    }
}
