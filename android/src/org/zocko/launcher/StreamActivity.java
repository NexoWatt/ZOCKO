package org.zocko.launcher;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.os.Bundle;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;
import java.net.URI;

/** Separate, non-exported screen. It has no native JS bridge and launches no intents. */
public final class StreamActivity extends Activity {
    private WebView web;
    private TextView site;
    private FrameLayout root;
    private View video, bar;
    private boolean l1, r1;
    private void leaveStream() {
        finish();
        overridePendingTransition(0,0);
    }
    @Override public boolean dispatchKeyEvent(KeyEvent event) {
        boolean down=event.getAction()==KeyEvent.ACTION_DOWN;
        switch(event.getKeyCode()) {
            case KeyEvent.KEYCODE_BUTTON_L1: l1=down; break;
            case KeyEvent.KEYCODE_BUTTON_R1: r1=down; break;
            case KeyEvent.KEYCODE_BUTTON_START:
                if(down && l1 && r1) { leaveStream(); return true; }
                break;
            case KeyEvent.KEYCODE_F10:
                if(down && event.getRepeatCount()==0) { leaveStream(); return true; }
                break;
        }
        return super.dispatchKeyEvent(event);
    }
    @Override public void onWindowFocusChanged(boolean focus) {
        super.onWindowFocusChanged(focus);
        if(!focus) {l1=false; r1=false;}
        else if(bar!=null)immersive();
    }
    private WebChromeClient.CustomViewCallback callback;
    private static final int FILL = ViewGroup.LayoutParams.MATCH_PARENT;

    static boolean open(MainActivity host, String url, boolean pc) {
        URI u = StreamPolicy.parse(url);
        if (u == null || (pc && !StreamPolicy.pcOrigin(u))) return false;
        host.runOnUiThread(() -> {
            if (host.canUpdate()) { host.startActivity(new Intent(host, StreamActivity.class)
                    .putExtra("site", url).putExtra("pc", pc)); host.overridePendingTransition(0,0); }
        });
        return true;
    }

    private Button button(String text, View.OnClickListener click) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextSize(13);
        b.setTextColor(Color.WHITE);
        b.setBackgroundColor(0xff1a2738);
        b.setMinWidth(0);
        b.setMinimumWidth(0);
        b.setOnClickListener(click);
        return b;
    }

    private void note(String text) {
        Toast.makeText(this, text, Toast.LENGTH_LONG).show();
    }

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        final URI entry = StreamPolicy.parse(getIntent().getStringExtra("site"));
        final boolean pc = getIntent().getBooleanExtra("pc", false);
        if (entry == null || (pc && !StreamPolicy.pcOrigin(entry))) { finish(); return; }
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        root = new FrameLayout(this);
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        LinearLayout tools = new LinearLayout(this);
        bar = tools;
        tools.setGravity(Gravity.CENTER_VERTICAL);
        tools.setBackgroundColor(0xff141e2e);
        site = new TextView(this);
        site.setTextColor(Color.WHITE);
        site.setTextSize(13);
        site.setSingleLine(true);
        site.setText(entry.getHost());
        Button home=button("‹  ZOCKO",v->leaveStream());
        home.setTextColor(0xffdfff54);
        home.setBackgroundColor(0xff141e2e);
        home.setContentDescription("Zurück zu ZOCKO · L1 + R1 + Start");
        tools.addView(home);
        tools.addView(site, new LinearLayout.LayoutParams(0, -2, 1));
        tools.addView(button("Neu laden", v -> web.reload()));
        tools.addView(button("Vollbild", v -> {
            note("Zurück zeigt die Leiste. L1 + R1 + Start oder F10 öffnet ZOCKO.");
            bar.setVisibility(View.GONE);
            immersive();
        }));
        layout.addView(tools, FILL, (int) (44 * getResources().getDisplayMetrics().density));
        web = new WebView(this);
        layout.addView(web, new LinearLayout.LayoutParams(FILL, 0, 1));
        root.addView(layout, FILL, FILL);
        setContentView(root);
        WebSettings s = web.getSettings();
        s.setAllowContentAccess(false);
        s.setAllowFileAccess(false);
        s.setAllowFileAccessFromFileURLs(false);
        s.setAllowUniversalAccessFromFileURLs(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setGeolocationEnabled(false);
        s.setJavaScriptCanOpenWindowsAutomatically(false);
        s.setSupportMultipleWindows(false);
        s.setMediaPlaybackRequiresUserGesture(false);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, false);
        web.setDownloadListener((url, agent, disposition, mime, size) -> note("Downloads und App-Installationen sind hier gesperrt."));
        web.setWebViewClient(new WebViewClient() {
            private boolean allowed(String url) {
                URI to = StreamPolicy.parse(url);
                return to != null && (!pc || StreamPolicy.sameOrigin(entry, to));
            }
            @Override public boolean shouldOverrideUrlLoading(WebView w, WebResourceRequest r) {
                if (!r.isForMainFrame()) return !"https".equals(r.getUrl().getScheme());
                if (allowed(r.getUrl().toString())) return false;
                note("Dieser Link ist in ZOCKO nicht verfügbar.");
                return true;
            }
            @Override public void onPageStarted(WebView w, String url, android.graphics.Bitmap image) {
                if (!allowed(url)) { w.stopLoading(); finish(); return; }
                site.setText(URI.create(url).getHost());
                bar.setVisibility(View.VISIBLE);
            }
            @Override public void onReceivedError(WebView w, WebResourceRequest req, WebResourceError error) {
                if (req.isForMainFrame()) {
                    bar.setVisibility(View.VISIBLE);
                    note("Seite nicht erreichbar. Prüfe Verbindung, Adresse und Zertifikat.");
                }
            }
            @Override public boolean onRenderProcessGone(WebView w, RenderProcessGoneDetail d) {
                destroyWeb(); finish(); return true;
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public void onShowCustomView(View view, CustomViewCallback cb) {
                if (video != null) { cb.onCustomViewHidden(); return; }
                video = view; callback = cb;
                root.addView(view, FILL, FILL);
                immersive();
            }
            @Override public void onHideCustomView() { leaveVideo(); }
        });
        web.requestFocus();
        web.loadUrl(entry.toString());
    }

    private void immersive() {
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY |
                View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_FULLSCREEN);
    }

    private void leaveVideo() {
        if (video == null) return;
        root.removeView(video);
        video = null;
        WebChromeClient.CustomViewCallback cb = callback;
        callback = null;
        cb.onCustomViewHidden();
    }

    @Override public void onBackPressed() {
        if (video != null) leaveVideo();
        else if (bar.getVisibility() == View.GONE) bar.setVisibility(View.VISIBLE);
        else if (web != null && web.canGoBack()) web.goBack();
        else finish();
    }

    private void destroyWeb() {
        if (web == null) return;
        ((ViewGroup)web.getParent()).removeView(web);
        web.destroy();
        web = null;
    }

    @Override protected void onPause() { if (web != null) web.onPause(); super.onPause(); }
    @Override protected void onResume() { super.onResume(); if (web != null) web.onResume(); }
    @Override protected void onDestroy() { leaveVideo(); destroyWeb(); super.onDestroy(); }
}
