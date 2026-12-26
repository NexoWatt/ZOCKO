package org.zocko.launcher;

import android.app.*;
import android.content.res.AssetManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.*;
import android.webkit.*;
import android.widget.*;
import org.json.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.Collections;

/** Offline WebView. A different origin per installation, no launcher bridge or guest URLs. */
public final class WinActivity extends Activity {
    private WebView screen;
    private String origin, id, config;
    private boolean erase, exiting, prompt;
    private long deadline;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        id = getIntent().getStringExtra("id");
        erase = getIntent().getBooleanExtra("erase", false);
        if (WinLibrary.load(this, id) == null) { finish(); return; }
        origin = "https://w-" + id + ".zocko.invalid";
        try {
            config = "window.ZWIN=" + new JSONObject().put("id",id).put("erase",erase)
                    .put("exe",getIntent().getStringExtra("exe")).put("width",800).put("height",600) + ";";
        } catch (JSONException invalid) { finish(); return; }
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        layout.setBackgroundColor(0xff080e18);
        setContentView(layout);
        screen = new WebView(this);
        screen.setBackgroundColor(0xff080e18);
        screen.setOverScrollMode(View.OVER_SCROLL_NEVER);
        if (!erase) {
            HorizontalScrollView bar = new HorizontalScrollView(this);
            LinearLayout keys = new LinearLayout(this);
            bar.addView(keys);
            layout.addView(bar, -1, Math.round(38*getResources().getDisplayMetrics().density));
            TextView back = button(keys, "‹   ZOCKO");
            back.setTextColor(0xffdfff54);
            back.setOnClickListener(v -> onBackPressed());
            button(keys,"Titelbild setzen").setOnClickListener(v -> cover());
            String[] labels = {"Esc","Enter","Space","Tab","←","↑","↓","→","Strg","Alt","Shift","⌫","W","A","S","D","F1","F2","F3","F4","F5","F6","F7","F8","F9","F10","F11","F12"};
            String[] codes = {"Escape","Enter","Space","Tab","ArrowLeft","ArrowUp","ArrowDown","ArrowRight",
                    "ControlLeft","AltLeft","ShiftLeft","Backspace","KeyW","KeyA","KeyS","KeyD"};
            for (int i=0; i<labels.length; i++) {
                String code = i < codes.length ? codes[i] : labels[i];
                TextView key = button(keys, labels[i]);
                key.setOnTouchListener((v,e) -> {
                    int action = e.getActionMasked();
                    if (action == MotionEvent.ACTION_DOWN || action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                        boolean down = action == MotionEvent.ACTION_DOWN;
                        v.setBackgroundColor(down ? 0xff426678 : 0xff172335);
                        screen.evaluateJavascript("window.ZWinEngine?.key?.('" + code + "'," + down + ")",null);
                    }
                    return true;
                });
            }
        }
        layout.addView(screen, new LinearLayout.LayoutParams(-1,0,1));
        WebSettings settings = screen.getSettings();
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setMediaPlaybackRequiresUserGesture(false);
        settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setBlockNetworkLoads(true);
        screen.setDownloadListener((url,ua,disposition,mime,length) -> {});
        screen.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView w, WebResourceRequest r) { return true; }
            @Override public WebResourceResponse shouldInterceptRequest(WebView w, WebResourceRequest r) {
                try {
                    Uri uri = r.getUrl();
                    if ("GET".equals(r.getMethod()) && origin.equals(uri.getScheme()+"://"+uri.getEncodedAuthority())) {
                        return resource(uri.getEncodedPath());
                    }
                } catch (RuntimeException | IOException ignored) { }
                return denied();
            }
            @Override public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
                notice("Die Windows-Laufzeit wurde beendet. Prüfe den freien Arbeitsspeicher.");
                finish();
                return true;
            }
        });
        screen.loadUrl(origin + "/index.html");
        screen.requestFocus();
        if (erase) { exiting=true; startPolling(); }
    }

    // User-requested screenshot of this game's content only. Never capture the system or other apps.
    private void cover() {
        if (exiting || screen == null || screen.getHeight() == 0) return;
        int[] pos = new int[2];
        screen.getLocationInWindow(pos);
        android.graphics.Rect area = new android.graphics.Rect(pos[0], pos[1],
                pos[0]+screen.getWidth(), pos[1]+screen.getHeight());
        int width=384, height=Math.max(1,Math.min(384,width * area.height()/area.width()));
        android.graphics.Bitmap thumb = android.graphics.Bitmap.createBitmap(width,height,android.graphics.Bitmap.Config.ARGB_8888);
        try {
            PixelCopy.request(getWindow(), area, thumb, result -> {
                if (screen == null || isFinishing()) { thumb.recycle(); return; }
                boolean saved = false;
                if (result == PixelCopy.SUCCESS) {
                    ByteArrayOutputStream data = new ByteArrayOutputStream();
                    if (thumb.compress(android.graphics.Bitmap.CompressFormat.JPEG,82,data))
                        saved = WinLibrary.cover(this,id,data.toByteArray());
                }
                thumb.recycle();
                notice(saved ? "Titelbild für dieses Spiel gespeichert." : "Aufnahme nicht möglich.");
            }, screen.getHandler());
        } catch (IllegalArgumentException ignored) {
            thumb.recycle();
            notice("Aufnahme nicht möglich.");
        }
    }

    private TextView button(LinearLayout bar, String text) {
        TextView view = new TextView(this);
        view.setTextColor(Color.WHITE);
        view.setBackgroundColor(0xff172335);
        view.setText(text);
        view.setGravity(Gravity.CENTER);
        view.setTextSize(14);
        int padding = Math.round(14 * getResources().getDisplayMetrics().density);
        view.setPadding(padding,0,padding,0);
        bar.addView(view,-2,-1);
        return view;
    }

    private static WebResourceResponse denied() {
        return new WebResourceResponse("text/plain","UTF-8",403,"Forbidden",Collections.emptyMap(),
                new ByteArrayInputStream(new byte[0]));
    }

    private WebResourceResponse resource(String path) throws IOException {
        String mime;
        InputStream input = null;
        switch (path) {
            case "/index.html": mime="text/html"; break;
            case "/config.js":
                mime="text/javascript";
                input = new ByteArrayInputStream(config.getBytes(StandardCharsets.UTF_8)); break;
            case "/boxedwine.css": mime="text/css"; break;
            case "/boot.js": case "/fsfs.js": case "/boxedwine-shell.js": case "/boxedwine.js":
                mime="text/javascript"; break;
            case "/boxedwine.wasm": mime="application/wasm"; break;
            case "/package.zip":
                mime="application/zip";
                input = new FileInputStream(new File(WinLibrary.folder(this,id),"package.zip")); break;
            case "/wine.zip": mime="application/zip"; break;
            default: return denied();
        }
        if (input == null) input = getAssets().open("windows"+path, AssetManager.ACCESS_STREAMING);
        return new WebResourceResponse(mime,mime.startsWith("text/")?"UTF-8":null,200,"OK",
                Collections.singletonMap("Cache-Control","no-store"),input);
    }

    private void notice(String message) { Toast.makeText(this,message,Toast.LENGTH_LONG).show(); }
    @Override public void onBackPressed() {
        if (exiting || screen == null) return;
        exiting = true;
        screen.evaluateJavascript("window.ZWinEngine?.flush()",null);
        startPolling();
    }

    private void startPolling() {
        deadline = SystemClock.uptimeMillis() + 20000L;
        screen.postDelayed(this::poll,180);
    }
    private void poll() {
        if (screen == null || isFinishing() || prompt || !exiting) return;
        if (SystemClock.uptimeMillis() > deadline) { failed(); return; }
        String check = erase ? "window.ZWinEngine?.eraseState" :
                "(window.ZWinEngine ? ZWinEngine.flushState : 'ok')";
        screen.postDelayed(this::poll,300);
        screen.evaluateJavascript(check, result -> {
            if (screen == null || isFinishing() || prompt || !exiting) return;
            if ("\"error\"".equals(result)) { failed(); return; }
            if (!"\"ok\"".equals(result)) return;
            exiting = false;
            if (erase) {
                notice(WinLibrary.remove(this,id) ? "Spiel und lokale Daten entfernt." : "Paket konnte nicht entfernt werden.");
                finish();
                return;
            }
            screen.evaluateJavascript("window.ZWinEngine?.ready ? ZWinEngine.installed() : null", value -> {
                if (value != null && value.startsWith("[")) {
                    try { WinLibrary.updateInstalled(this,id,new JSONArray(value)); } catch (JSONException ignored) { }
                }
                finish();
            });
        });
    }
    private void failed() {
        if (erase) { notice("Entfernen fehlgeschlagen. Bitte erneut versuchen."); finish(); return; }
        prompt=true;
        new AlertDialog.Builder(this).setMessage("Windows konnte das Speichern nicht bestätigen.")
                .setCancelable(false).setPositiveButton("Erneut versuchen", (d,b) -> {
                    prompt=false; exiting=false; onBackPressed();
                }).setNegativeButton("Ohne Bestätigung beenden", (d,b) -> finish()).show();
    }
    @Override protected void onPause() {
        if (screen != null && !erase && !exiting) screen.evaluateJavascript("window.ZWinEngine?.flush()",null);
        if (screen != null) screen.onPause();
        super.onPause();
    }
    @Override protected void onResume() {
        super.onResume();
        if (screen != null) screen.onResume();
    }
    @Override protected void onDestroy() {
        if (screen != null) {
            ((ViewGroup) screen.getParent()).removeView(screen);
            screen.destroy();
            screen=null;
        }
        super.onDestroy();
    }
}
