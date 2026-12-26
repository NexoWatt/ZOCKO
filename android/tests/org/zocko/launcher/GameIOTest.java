package org.zocko.launcher;
import java.io.*;
import java.nio.file.Files;
import java.util.*;
import java.util.zip.*;
public class GameIOTest {
 public static void main(String[] args)throws Exception{
    File dir=Files.createTempDirectory("native").toFile();
    try(ZipFile zip=new ZipFile("android/assets/starter.zip")){
        int count=0;
        Enumeration<? extends ZipEntry> list=zip.entries();
        while(list.hasMoreElements()){
            ZipEntry entry=list.nextElement();
            String name=entry.getName();
            if(!(name.endsWith(".elf")||name.endsWith(".exe")))continue;
            String system=name.split("/")[2],ext=name.substring(name.length()-3);
            File dest=new File(dir,"game."+ext);
            try(InputStream input=zip.getInputStream(entry)){
                GameIO.stage(input,dest,system,ext,entry.getSize(),n->{});
            }
            assert dest.length()==entry.getSize();
            count++;
        }
        assert count==4;
        assert GameIO.key("rom:12").matches("[a-f0-9]{64}");
        assert GameIO.limit("ps2","iso")>Integer.MAX_VALUE;
        assert GameIO.limit("psx","../../exe")==0;
        for(int magic:new int[]{0x80371240,0x37804012,0x40123780}){
            byte[] header=new byte[64];java.nio.ByteBuffer.wrap(header).putInt(magic);
            assert GameIO.header("n64","z64",header,64);
        }
        assert !GameIO.header("n64","z64",new byte[128],128);
        File dest=new File(dir,"game.iso");
        try{
            GameIO.stage(new ByteArrayInputStream(new byte[128]),dest,"ps2","iso",4000,n->{});
            throw new AssertionError();
        }catch(IOException expected){assert !dest.exists();}
        try{
            GameIO.stage(new ByteArrayInputStream(new byte[4096]),dest,"ps2","iso",-1,n->{throw new IOException();});
            throw new AssertionError();
        }catch(IOException expected){assert !dest.exists();}
        System.out.println("OK · 4 PlayStation titles, N64 byte orders, sizes, cancellation and staging rollback");
    }finally{WinImport.clean(dir);}
 }
}
