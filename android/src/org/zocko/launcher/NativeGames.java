package org.zocko.launcher;

import android.content.*;
import android.content.res.AssetFileDescriptor;
import android.net.Uri;
import android.util.Base64;
import android.widget.Toast;
import java.io.*;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.zip.*;
import org.json.*;

/** Resolve only opaque launcher records and the four fixed starter games, never JS paths. */
final class NativeGames {
    private static final AtomicBoolean running=new AtomicBoolean();
    private NativeGames() {}

    static String consoleName(String system) {
        switch(system) {
            case "psx": return "PlayStation";
            case "ps2": return "PlayStation 2";
            case "n64": return "Nintendo 64";
            default: return "GALAXIO OS";
        }
    }

    static String core(String system) {
        switch(system) {
            case "psx": return "pcsx_rearmed";
            case "ps2": return "play";
            case "n64": return "parallel_n64";
            default: return "";
        }
    }
    static boolean ready(Context ctx,String system) {
        File dir=new File(ctx.getApplicationInfo().nativeLibraryDir);
        return !core(system).isEmpty() && new File(dir,"libzockoretro.so").isFile()
                && new File(dir,"lib"+core(system)+".so").isFile();
    }

    static JSONArray supported(Context ctx) {
        JSONArray systems=new JSONArray();
        for(String system:new String[]{"psx","ps2","n64"})if(ready(ctx,system))systems.put(system);
        return systems;
    }

    static void decorate(Context ctx,JSONArray games) throws JSONException {
        int covers=0;
        for(int i=0;i<games.length();i++){
            JSONObject row=games.getJSONObject(i);
            String system=row.optString("system");
            if(GameIO.limit(system,row.optString("ext"))==0 || !ready(ctx,system))continue;
            row.put("internal",true);
            if(covers>=64)continue;
            File cover=new File(ctx.getFilesDir(),"retro/saves/"+GameIO.key(row.optString("id"))+"/cover.jpg");
            long len=cover.length();
            if(len<=0 || len>120*1024)continue;
            try(DataInputStream stream=new DataInputStream(new FileInputStream(cover))) {
                byte[] jpg=new byte[(int)len];stream.readFully(jpg);
                row.put("nativeCover",Base64.encodeToString(jpg,Base64.NO_WRAP));covers++;
            } catch(IOException ignored) {}
        }
    }

    private static String bundled(String id) {
        switch(id) {
            case "pack:sternwache": return "psx/sternwache.exe";
            case "pack:schaltwerk": return "psx/schaltwerk.exe";
            case "pack:funkfeuer": return "ps2/funkfeuer.elf";
            case "pack:blitzlicht": return "ps2/blitzlicht.elf";
            default: return null;
        }
    }

    static boolean play(MainActivity host,GameLibrary library,String id) {
        if(id==null||id.length()>80||!(id.startsWith("rom:")||bundled(id)!=null)||!running.compareAndSet(false,true))return false;
        final Transfer progress=new Transfer(host,"Spiel wird vorbereitet");
        new Thread(()->{
            Intent launch=null;
            String message="Spieldatei nicht erreichbar. Bitte den Zugriff erneuern.";
            try {
                String starter=bundled(id), key=GameIO.key(id);
                JSONObject saved=starter==null?library.resolve(id):null;
                if(starter==null&&saved==null)throw new FileNotFoundException();
                String system=starter==null?saved.optString("system"):starter.substring(0,3);
                String ext=starter==null?saved.optString("ext"):GameLibrary.extension(starter);
                if(GameIO.limit(system,ext)==0)throw new IOException(consoleName(system)+" unterstützt dieses Dateiformat hier nicht.");
                if(!ready(host,system))throw new IOException("Spiele für "+consoleName(system)+" sind auf diesem Gerät nicht verfügbar.");
                String title=starter==null?saved.optString("name"):starter.substring(4,starter.lastIndexOf('.'));
                File root=new File(host.getFilesDir().getCanonicalFile(),"retro/games");
                // Keep one staged game. Saves live outside this cache. Never touch original documents.
                File[] dirs=root.listFiles();
                if(dirs!=null)for(File dir:dirs)if(dir.getName().matches("[0-9a-f]{64}")&&dir.getCanonicalFile().equals(dir)){
                    File[] prior=dir.listFiles();
                    if(prior!=null)for(File f:prior)if(f.getName().matches("game([.][a-z0-9]+|-[0-9]+[.]part)"))f.delete();
                    dir.delete();
                }
                File file=new File(root,key+"/game."+ext);
                if(starter!=null){
                    try(ZipInputStream zip=new ZipInputStream(host.getAssets().open("starter.zip"))){
                        ZipEntry e;
                        while((e=zip.getNextEntry())!=null&&!e.getName().equals("ZOCKO/ROMs/"+starter))zip.closeEntry();
                        if(e==null) throw new FileNotFoundException();
                        GameIO.stage(zip,file,system,ext,e.getSize(),progress);
                    }
                } else {
                    Uri uri=Uri.parse(saved.optString("uri"));
                    if(!"content".equals(uri.getScheme()))throw new FileNotFoundException();
                    try(AssetFileDescriptor fd=host.getContentResolver().openAssetFileDescriptor(uri,"r")){
                        if(fd==null)throw new FileNotFoundException();
                        try(InputStream input=fd.createInputStream()){
                            GameIO.stage(input,file,system,ext,fd.getLength(),progress);
                        }
                    }
                }
                launch=new Intent(host,NativePlayerActivity.class).putExtra("id",id)
                        .putExtra("system",system).putExtra("path",file.getAbsolutePath())
                        .putExtra("title",title).putExtra("gameId",key);
            } catch(IOException error){
                if(error.getClass()==IOException.class&&error.getMessage()!=null&&error.getMessage().length()<100)message=error.getMessage();
            } catch(RuntimeException ignored) {
            } finally {
                progress.close();
                final Intent result=launch;
                final String status=message;
                host.runOnUiThread(()->{
                    running.set(false);
                    if(!host.canUpdate())return;
                    if(result!=null)host.startActivity(result);
                    else Toast.makeText(host,status,Toast.LENGTH_LONG).show();
                });
            }
        },"ZockoStage").start();
        return true;
    }
}
