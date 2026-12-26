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
import java.util.concurrent.atomic.AtomicBoolean;

/** One private zip and a separate virtual Windows disk per explicit import. */
final class WinLibrary {
    private static final AtomicBoolean busy = new AtomicBoolean();
    private WinLibrary() {}
    static boolean busy(){return busy.get();}
    private static SharedPreferences prefs(Context c){
        return c.getSharedPreferences("win32",Context.MODE_PRIVATE);
    }
    static boolean id(String s){return s!=null&&s.matches("[a-f0-9]{32}");}
    static File folder(Context c,String key){
        if(!id(key))throw new IllegalArgumentException();
        return new File(c.getFilesDir(),"windows/"+key);
    }
    static JSONObject load(Context c,String key){
        if(!id(key))return null;
        try {
            JSONObject obj=new JSONObject(prefs(c).getString(key,"{}"));
            if(!key.equals(obj.getString("id"))||!new File(folder(c,key),"package.zip").isFile())return null;
            return obj;
        }catch(JSONException|RuntimeException invalid){return null;}
    }
    static String list(Context c){
        try {
            JSONArray games=new JSONArray();
            for(String key:prefs(c).getAll().keySet()){
                JSONObject obj=load(c,key);
                if(obj!=null)games.put(obj);
            }
            return new JSONObject().put("busy",busy()).put("games",games).toString();
        }catch(JSONException error){return "{}";}
    }
    static boolean remove(Context c,String key){
        if(!id(key))return false;
        File dir=folder(c,key);
        for(String name:new String[]{"package.zip","source.tmp"}){
            File file=new File(dir,name);
            if(file.exists()&&!file.delete())return false;
        }
        if(dir.exists())dir.delete();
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
    static void add(MainActivity host, Uri uri){
        if(!busy.compareAndSet(false,true)){ host.winDone("Eine Datei wird bereits eingelesen.");return; }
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
                List<String> exes;
                try(InputStream input=host.getContentResolver().openInputStream(uri)){
                    if(input==null)throw new IOException();
                    exes=WinPackage.pack(input,name,dir);
                }
                JSONObject game=new JSONObject().put("name",name.substring(0,name.length()-4))
                    .put("id",key).put("files",new JSONArray(exes)).put("installed",new JSONArray())
                    .put("time",System.currentTimeMillis());
                if(!prefs(host).edit().putString(key,game.toString()).commit())throw new IOException();
                done=true;
                message="Lokal hinzugefügt. Wähle die EXE zum Spielen oder Installieren.";
            }catch(IOException e){
                if(e.getMessage()!=null && e.getMessage().length()<100)message=e.getMessage();
            }catch(RuntimeException|JSONException ignored){}
            finally{
                if(!done)remove(host,key);
                busy.set(false);
                final String result=message;
                host.runOnUiThread(()->host.winDone(result));
            }
        },"ZockoWinImport").start();
    }
    static boolean action(MainActivity host,String act,String key,int index){
        if(busy()||act==null)return false;
        if("add".equals(act))return host.winPick();
        JSONObject game=load(host,key);
        if(game==null)return false;
        String executable="";
        if("files".equals(act)||"installed".equals(act)){
            JSONArray entries=game.optJSONArray(act);
            if(index<0||entries==null||index>=entries.length())return false;
            executable=entries.optString(index);
            if(!("installed".equals(act)?WinPackage.installed(executable):WinPackage.path(executable)))return false;
        }else if(!"desktop".equals(act)&&!"remove".equals(act))return false;
        Intent launch=new Intent(host,WinActivity.class).putExtra("id",key).putExtra("exe",executable)
            .putExtra("erase","remove".equals(act));
        host.runOnUiThread(()->{if(host.canUpdate())host.startActivity(launch);});
        return true;
    }
}
