package org.zocko.launcher;

import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.database.Cursor;
import android.net.Uri;
import android.provider.OpenableColumns;
import org.json.*;
import java.io.*;
import java.util.*;
import java.util.zip.ZipException;
import java.util.concurrent.atomic.AtomicBoolean;

/** Persistent Windows games. Only opaque IDs and previously inspected entry points may launch. */
final class WinLibrary {
    private static final AtomicBoolean busy = new AtomicBoolean();
    private WinLibrary() {}
    static boolean capable(){
        return android.os.Build.VERSION.SDK_INT>=31 && android.os.Process.is64Bit()
                && Arrays.asList(android.os.Build.SUPPORTED_ABIS).contains("arm64-v8a")
                && android.system.Os.sysconf(android.system.OsConstants._SC_PAGESIZE)==4096;
    }
    static boolean busy(){return busy.get();}
    private static SharedPreferences prefs(Context c){
        return c.getSharedPreferences("win32",Context.MODE_PRIVATE);
    }
    static boolean id(String s){return s!=null&&s.matches("[a-f0-9]{32}");}
    static File folder(Context c,String key){
        if(!id(key))throw new IllegalArgumentException();
        return new File(c.getFilesDir(),"windows/"+key);
    }
    private static File prefix(Context c,String key){
        if(!id(key))throw new IllegalArgumentException();
        return new File(c.getFilesDir(),"w64/"+key);
    }
    static JSONObject load(Context c,String key){
        if(!id(key))return null;
        try {
            JSONObject obj=new JSONObject(prefs(c).getString(key,"{}"));
            if(!key.equals(obj.getString("id")))return null;
            File dir=folder(c,key);
            if(obj.optBoolean("nativeMode")?!new File(dir,"files").isDirectory():!new File(dir,"package.zip").isFile())return null;
            return obj;
        }catch(JSONException|RuntimeException invalid){return null;}
    }
    static String list(Context c){
        try {
            JSONArray games=new JSONArray();
            for(String key:prefs(c).getAll().keySet()){
                JSONObject obj=load(c,key);
                if(obj!=null){
                    if(obj.optBoolean("nativeMode")){
                        File pic=new File(prefix(c,key),"cover.jpg");
                        long len=pic.length();
                        if(len>0&&len<=120*1024&&!java.nio.file.Files.isSymbolicLink(pic.toPath())){
                            try(DataInputStream input=new DataInputStream(new FileInputStream(pic))){
                                byte[] jpg=new byte[(int)len];input.readFully(jpg);
                                obj.put("cover",android.util.Base64.encodeToString(jpg,android.util.Base64.NO_WRAP));
                            }catch(IOException ignored){}
                        }
                    }
                    games.put(obj);
                }
            }
            return new JSONObject().put("x64Available",capable()).put("busy",busy()).put("games",games).toString();
        }catch(JSONException error){return "{}";}
    }
    static boolean remove(Context c,String key){
        if(!id(key))return false;
        // A killed guest may leave this directory read-only. Never chmod through a link.
        File devices=new File(prefix(c,key),"p/dosdevices");
        try {
            File trusted=new File(c.getFilesDir().getCanonicalFile(),"w64/"+key+"/p/dosdevices");
            if(devices.isDirectory()&&devices.getCanonicalFile().equals(trusted))
                android.system.Os.chmod(devices.getPath(),0700);
        } catch(IOException|android.system.ErrnoException invalid){return false;}
        if(!WinImport.clean(prefix(c,key))||!WinImport.clean(folder(c,key)))return false;
        return prefs(c).edit().remove(key).commit();
    }
    static boolean cover(Context c,String key,byte[] jpg){
        JSONObject obj=load(c,key);
        if(obj==null||jpg.length>128*1024)return false;
        try{
            obj.put("cover",android.util.Base64.encodeToString(jpg,android.util.Base64.NO_WRAP));
            prefs(c).edit().putString(key,obj.toString()).apply();
            return true;
        }catch(JSONException invalid){return false;}
    }
    static void updateInstalled(Context c,String key,JSONArray installed){
        JSONObject obj=load(c,key);
        if(obj==null)return;
        try{
            JSONArray ready=new JSONArray();
            Set<String> seen=new HashSet<>();
            for(int i=0;i<Math.min(160,installed.length());i++){
                String path=installed.optString(i);
                if(WinPackage.installed(path)&&seen.add(path))ready.put(path);
            }
            obj.put("installed",ready);
            prefs(c).edit().putString(key,obj.toString()).apply();
        }catch(JSONException ignored){}
    }
    static void add(MainActivity host, Uri uri,boolean preferNative){
        if(!busy.compareAndSet(false,true)){ host.winDone("Eine Datei wird bereits eingelesen.");return; }
        Transfer transfer=new Transfer(host,"Windows-Spiel importieren");
        new Thread(()->{
            String key=UUID.randomUUID().toString().replace("-","");
            String message="Import abgebrochen. Prüfe Dateiformat und Speicherplatz.";
            boolean done=false;
            try {
                String name;
                try(Cursor cursor=host.getContentResolver().query(uri,new String[]{OpenableColumns.DISPLAY_NAME},null,null,null)){
                    if(cursor==null||!cursor.moveToFirst()||cursor.isNull(0))throw new IOException();
                    name=cursor.getString(0);
                }
                File dir=folder(host,key);
                if(!dir.mkdirs())throw new IOException();
                WinImport.Result record;
                try(InputStream input=host.getContentResolver().openInputStream(uri)){
                    if(input==null)throw new IOException();
                    record=WinImport.read(input,name,dir,preferNative,transfer);
                }
                if(record.nativeMode&&!capable())throw new IOException("Große Spiele und x64 benötigen Android 12+, ARM64 und 4-KiB-Speicherseiten.");
                JSONObject game=new JSONObject().put("name",name.substring(0,name.length()-4))
                    .put("id",key).put("files",new JSONArray(record.programs)).put("installed",new JSONArray())
                    .put("nativeMode",record.nativeMode).put("x64",record.x64).put("bytes",record.size)
                    .put("time",System.currentTimeMillis());
                if(!prefs(host).edit().putString(key,game.toString()).commit())throw new IOException();
                done=true;
                message="Lokal hinzugefügt. Wähle die EXE zum Spielen oder Installieren.";
            }catch(ZipException e){message="ZIP-Datei beschädigt, verschlüsselt oder nicht unterstützt.";}
            catch(IOException e){
                if(e.getMessage()!=null && e.getMessage().length()<100)message=e.getMessage();
            }catch(RuntimeException|JSONException ignored){}
            finally{
                if(!done)remove(host,key);
                busy.set(false);
                transfer.close();
                final String result=message;
                host.runOnUiThread(()->host.winDone(result));
            }
        },"ZockoWinImport").start();
    }
    static void rescan(MainActivity host,String key,boolean erase){
        if(!id(key)||!busy.compareAndSet(false,true))return;
        new Thread(()->{
            String message=erase?"Entfernen fehlgeschlagen.":"Spielordner nicht erreichbar.";
            try {
                if(erase){
                    if(remove(host,key))message="Spiel und lokale Installation entfernt.";
                } else {
                    List<String> names=WinImport.installed(new File(prefix(host,key),"p/drive_c"));
                    updateInstalled(host,key,new JSONArray(names));
                    message=names.isEmpty()?"Keine installierte EXE auf C: gefunden.":"Spiele auf C: aktualisiert.";
                }
            }catch(IOException|RuntimeException ignored){}
            finally{
                busy.set(false);
                final String result=message;
                host.runOnUiThread(()->host.winResult(result));
            }
        },"ZockoWinDisk").start();
    }
    static boolean action(MainActivity host,String act,String key,int index){
        if(busy()||act==null)return false;
        if("add".equals(act)||"add64".equals(act))return host.winPick("add64".equals(act));
        JSONObject game=load(host,key);
        if(game==null)return false;
        boolean nativeMode=game.optBoolean("nativeMode");
        if(nativeMode&&("remove".equals(act)||"scan".equals(act))){
            rescan(host,key,"remove".equals(act));return true;
        }
        if(nativeMode&&!capable())return false;
        String executable="";
        if("files".equals(act)||"installed".equals(act)){
            JSONArray entries=game.optJSONArray(act);
            if(index<0||entries==null||index>=entries.length())return false;
            executable=entries.optString(index);
            if(!("installed".equals(act)?WinPackage.installed(executable):WinPackage.path(executable)))return false;
        }else if(!"desktop".equals(act)&&!"remove".equals(act))return false;
        Intent launch=new Intent(host,nativeMode?Win64Activity.class:WinActivity.class)
            .putExtra("id",key).putExtra("exe",executable)
            .putExtra("dir",new File(folder(host,key),"files").getAbsolutePath())
            .putExtra("erase","remove".equals(act));
        host.runOnUiThread(()->{
            if(host.canUpdate()){
                if(nativeMode)host.winStart(key,launch);
                else host.startActivity(launch);
            }
        });
        return true;
    }
}
