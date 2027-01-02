package org.zocko.launcher;

import android.app.Activity;
import android.app.AlertDialog;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.Rect;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.system.Os;
import android.view.*;
import android.widget.*;
import com.winlator.alsaserver.ALSAClient;
import com.winlator.renderer.ViewTransformation;
import com.winlator.widget.XServerView;
import com.winlator.xconnector.UnixSocketConfig;
import com.winlator.xenvironment.components.*;
import com.winlator.xserver.Pointer;
import com.winlator.xserver.ScreenInfo;
import com.winlator.xserver.XKeycode;
import com.winlator.xserver.XServer;
import java.io.*;
import java.util.concurrent.atomic.AtomicBoolean;
import static com.winlator.xserver.XKeycode.*;

/** A separate, non-exported activity in this APK. The guest has no launcher JS bridge. */
public final class Win64Activity extends Activity {
    private final AtomicBoolean closing = new AtomicBoolean();
    private Wine64 wine;
    private XServer server;
    private XServerView display;
    private XServerComponent x11;
    private SysVSharedMemoryComponent shm;
    private ALSAServerComponent audio;
    private TextView status;
    private boolean right, pressed;
    private volatile boolean showing;
    private boolean capturing;
    private final Object lifecycle = new Object();

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        try {
            if (!WinLibrary.capable()) throw new IOException();
            wine = new Wine64(this, getIntent().getStringExtra("id"),
                    getIntent().getStringExtra("dir"), getIntent().getStringExtra("exe"));
            System.loadLibrary("winlator");
            layout();
        } catch (Exception | LinkageError failure) {
            Toast.makeText(this,"Win64 benötigt ein kompatibles Android-12+-Gerät mit ARM64 und 4-KiB-Speicherseiten.",Toast.LENGTH_LONG).show();
            finish();
            return;
        }
        new Thread(this::launch,"ZockoWin64").start();
    }

    private void layout() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(0xff080e18);
        HorizontalScrollView bar = new HorizontalScrollView(this);
        LinearLayout keys = new LinearLayout(this);
        bar.addView(keys);
        root.addView(bar,-1,Math.round(42*getResources().getDisplayMetrics().density));
        button(keys,"‹  GALAXIO",null).setOnClickListener(v->onBackPressed());
        button(keys,"Cover",null).setOnClickListener(v->capture());
        button(keys,"Esc",KEY_ESC);
        button(keys,"Enter",KEY_ENTER);
        button(keys,"Space",KEY_SPACE);
        button(keys,"Tab",KEY_TAB);
        button(keys,"←",KEY_LEFT);
        button(keys,"↑",KEY_UP);
        button(keys,"↓",KEY_DOWN);
        button(keys,"→",KEY_RIGHT);
        TextView secondary=button(keys,"Rechtsklick",null);
        secondary.setOnClickListener(v->{
            right=!right;
            secondary.setTextColor(right?0xffdfff54:Color.WHITE);
        });
        button(keys,"Strg",KEY_CTRL_L);
        button(keys,"Shift",KEY_SHIFT_L);
        button(keys,"⌫",KEY_BKSP);
        for (String code : new String[]{"W","A","S","D","F1","F2","F3","F4","F5","F6","F7","F8","F9","F10","F11","F12"})
            button(keys,code,XKeycode.valueOf("KEY_"+code));
        FrameLayout body = new FrameLayout(this);
        root.addView(body,new LinearLayout.LayoutParams(-1,0,1));
        server = new XServer(this, new ScreenInfo(960,540));
        display = new XServerView(this,server);
        display.getRenderer().setCursorVisible(true);
        display.getRenderer().setCursorColor(Color.WHITE);
        server.setRenderer(display.getRenderer());
        body.addView(display);
        status=new TextView(this);
        status.setTextColor(0xffdfff54);
        status.setGravity(Gravity.CENTER);
        status.setPadding(20,24,20,24);
        status.setBackgroundColor(0xe7080e18);
        status.setText("Win64 · Lokale Laufzeit wird vorbereitet …");
        body.addView(status,new FrameLayout.LayoutParams(-1,-2,Gravity.CENTER));
        server.windowManager.addOnWindowModificationListener(new com.winlator.xserver.WindowManager.OnWindowModificationListener(){
            @Override public void onMapWindow(com.winlator.xserver.Window window){
                if (!showing && window.getWidth()>=120 && window.getHeight()>=70) {
                    showing=true;
                    runOnUiThread(()->{if (!closing.get()) status.setVisibility(View.GONE);});
                }
            }
        });
        display.setOnTouchListener((v,e)->{
            if (closing.get()) return true;
            ViewTransformation t=display.getRenderer().viewTransformation;
            if (t.aspect<=0) return true;
            int x=Math.round((e.getX()-t.viewOffsetX)/t.aspect);
            int y=Math.round((e.getY()-t.viewOffsetY)/t.aspect);
            Pointer.Button mouse=right?Pointer.Button.BUTTON_RIGHT:Pointer.Button.BUTTON_LEFT;
            int action=e.getActionMasked();
            if (action==MotionEvent.ACTION_DOWN || action==MotionEvent.ACTION_MOVE) {
                server.injectPointerMove(Math.max(0,Math.min(x,959)),Math.max(0,Math.min(y,539)));
                if (action==MotionEvent.ACTION_DOWN) { pressed=true;server.injectPointerButtonPress(mouse); }
            } else if (pressed && (action==MotionEvent.ACTION_UP || action==MotionEvent.ACTION_CANCEL)) {
                server.injectPointerButtonRelease(mouse);
                right=false;pressed=false;secondary.setTextColor(Color.WHITE);
            }
            return true;
        });
        setContentView(root);
        display.requestFocus();
    }

    // Explicit user action only. The Android controls are outside the GL surface.
    private void capture() {
        if (capturing || closing.get()) return;
        if (!showing || !display.getHolder().getSurface().isValid()) {
            Toast.makeText(this,"Warte auf das erste Spielbild.",Toast.LENGTH_SHORT).show();
            return;
        }
        ViewTransformation t=display.getRenderer().viewTransformation;
        Rect crop=new Rect(t.viewOffsetX,t.viewOffsetY,t.viewOffsetX+t.viewWidth,t.viewOffsetY+t.viewHeight);
        if (crop.isEmpty())return;
        capturing=true;
        Bitmap image=Bitmap.createBitmap(384,216,Bitmap.Config.ARGB_8888);
        try {
            PixelCopy.request(display,crop,image,result->{
                boolean ok=false;
                File temp=null;
                try {
                    if(result!=PixelCopy.SUCCESS || closing.get())return;
                    temp=File.createTempFile("cover-", ".jpg",wine.root);
                    try(FileOutputStream file=new FileOutputStream(temp)){
                        if(!image.compress(Bitmap.CompressFormat.JPEG,82,file))throw new IOException();
                    }
                    Os.rename(temp.getPath(),new File(wine.root,"cover.jpg").getPath());
                    ok=true;
                } catch(Exception ignored) {
                    if(temp!=null)temp.delete();
                } finally {
                    capturing=false;
                    image.recycle();
                    if(!closing.get())Toast.makeText(this,ok?"Cover gespeichert.":"Kein Bild verfügbar.",Toast.LENGTH_SHORT).show();
                }
            },new Handler(Looper.getMainLooper()));
        } catch(IllegalArgumentException unavailable) {
            image.recycle();capturing=false;
            Toast.makeText(this,"Kein Bild verfügbar.",Toast.LENGTH_SHORT).show();
        }
    }

    private TextView button(LinearLayout bar, String label, XKeycode code) {
        TextView v=new TextView(this);
        v.setText(label);
        v.setTextColor(code==null?0xffdfff54:Color.WHITE);
        v.setTextSize(15);
        v.setGravity(Gravity.CENTER);
        int px=Math.round(14*getResources().getDisplayMetrics().density);
        v.setPadding(px,0,px,0);
        v.setBackgroundColor(0xff172335);
        bar.addView(v,-2,-1);
        if(code!=null) v.setOnTouchListener((key,event)->{
            if(closing.get())return true;
            int a=event.getActionMasked();
            if(a==MotionEvent.ACTION_DOWN){server.injectKeyPress(code);key.setBackgroundColor(0xff426678);}
            if(a==MotionEvent.ACTION_UP || a==MotionEvent.ACTION_CANCEL){server.injectKeyRelease(code);key.setBackgroundColor(0xff172335);}
            return true;
        });
        return v;
    }

    private void launch() {
        try {
            wine.prepare();
            synchronized (lifecycle) {
                if(closing.get())return;
                String dir=wine.sockets.getAbsolutePath();
                shm=new SysVSharedMemoryComponent(server,UnixSocketConfig.create(dir,UnixSocketConfig.SYSVSHM_SERVER_PATH));
                shm.start();
                x11=new XServerComponent(server,UnixSocketConfig.create(dir,UnixSocketConfig.XSERVER_PATH));
                x11.start();
                ALSAClient.assignFramesPerBuffer(this);
                audio=new ALSAServerComponent(UnixSocketConfig.create(dir,UnixSocketConfig.ALSA_SERVER_PATH),new ALSAClient.Options());
                audio.start();
            }
            runOnUiThread(()->{
                if(!closing.get())status.setText("Win64 · Wine und Spiel starten …");
            });
            int code=wine.run();
            if(!closing.get()) {
                if(code==0 && showing)runOnUiThread(this::close);
                else error("Wine wurde beendet (Code "+code+"). Prüfe Spiel, Dateien und Gerätekompatibilität.");
            }
        } catch (Exception | LinkageError failure) {
            error("Die lokale Win64-Laufzeit konnte nicht starten. Prüfe freien Speicherplatz und Gerätekompatibilität.");
        }
    }

    private void error(String text) {
        runOnUiThread(()->{
            if(closing.get() || isFinishing() || isDestroyed())return;
            new AlertDialog.Builder(this).setTitle("Win64").setMessage(text)
                .setPositiveButton("Zurück zu GALAXIO OS",(d,w)->close()).setOnCancelListener(d->close()).show();
        });
    }

    @Override public boolean dispatchKeyEvent(KeyEvent event) {
        if(server!=null && !closing.get()) {
            XKeycode code=null;
            switch(event.getKeyCode()) {
                case KeyEvent.KEYCODE_BUTTON_A: case KeyEvent.KEYCODE_BUTTON_START: code=KEY_ENTER;break;
                case KeyEvent.KEYCODE_BUTTON_B: case KeyEvent.KEYCODE_BUTTON_SELECT: code=KEY_ESC;break;
                case KeyEvent.KEYCODE_BUTTON_X: code=KEY_SPACE;break;
                case KeyEvent.KEYCODE_BUTTON_Y: code=KEY_TAB;break;
                case KeyEvent.KEYCODE_DPAD_UP: code=KEY_UP;break;
                case KeyEvent.KEYCODE_DPAD_DOWN: code=KEY_DOWN;break;
                case KeyEvent.KEYCODE_DPAD_LEFT: code=KEY_LEFT;break;
                case KeyEvent.KEYCODE_DPAD_RIGHT: code=KEY_RIGHT;break;
            }
            if(code!=null) {
                if(event.getAction()==KeyEvent.ACTION_DOWN) server.injectKeyPress(code);
                else server.injectKeyRelease(code);
                return true;
            }
            if(event.getKeyCode()!=KeyEvent.KEYCODE_BACK && server.keyboard.onKeyEvent(event))return true;
        }
        return super.dispatchKeyEvent(event);
    }

    @Override public void onBackPressed() {
        if(closing.get())return;
        if(!showing){close();return;}
        new AlertDialog.Builder(this).setTitle("Windows beenden?")
            .setMessage("Speichere zuerst im Spiel. Nicht gespeicherte Änderungen gehen verloren.")
            .setPositiveButton("Beenden",(d,w)->close()).setNegativeButton("Weiter",null).show();
    }

    private void close() {
        if(!closing.compareAndSet(false,true))return;
        if(status!=null) {
            status.setVisibility(View.VISIBLE);
            status.setText("Zurück zu GALAXIO OS …");
        }
        new Thread(()->{
            if(wine!=null)wine.close();
            synchronized (lifecycle) {
                try {if(audio!=null)audio.stop();}catch(RuntimeException ignored){}
                try {if(x11!=null)x11.stop();}catch(RuntimeException ignored){}
                try {if(shm!=null)shm.stop();}catch(RuntimeException ignored){}
            }
            runOnUiThread(()->{if(!isDestroyed()){setResult(RESULT_OK);finish();}});
        },"Win64Stop").start();
    }
    @Override protected void onPause(){if(display!=null)display.onPause();super.onPause();}
    @Override protected void onResume(){super.onResume();if(display!=null)display.onResume();}
    @Override protected void onDestroy(){close();super.onDestroy();}
}
