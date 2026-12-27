package org.zocko.launcher;

import android.content.Intent;
import android.graphics.Color;
import android.os.Bundle;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;
import java.net.URI;

/** Separate, non-exported screen. It has no native JS bridge and launches no intents. */
public final class StreamActivity extends WebScreen {
    private WebView web;
    private TextView site;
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
        b.setTextSize(21);
        b.setPadding(0, 0, 0, 0);
        b.setTextColor(Color.WHITE);
        b.setSingleLine(true);
        b.setBackgroundResource(android.R.drawable.list_selector_background);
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
        LinearLayout layout = body();
        LinearLayout tools = toolbar(layout);
        site = new TextView(this);
        site.setTextColor(Color.WHITE);
        site.setTextSize(13);
        site.setSingleLine(true);
        site.setEllipsize(android.text.TextUtils.TruncateAt.START);
        site.setTextDirection(View.TEXT_DIRECTION_LTR);
        site.setText(entry.getRawAuthority());
        site.setPadding(dp(8), 0, dp(4), 0);
        tools.addView(site, new LinearLayout.LayoutParams(0, -2, 1));
        Button previous = button("←", v -> { if (web != null && web.canGoBack()) web.goBack(); });
        previous.setContentDescription("Vorherige Webseite");
        tools.addView(previous, dp(48), -1);
        Button next = button("→", v -> { if (web != null && web.canGoForward()) web.goForward(); });
        next.setContentDescription("Nächste Webseite");
        tools.addView(next, dp(48), -1);
        Button reload = button("↻", v -> { if (web != null) web.reload(); });
        reload.setContentDescription("Seite neu laden");
        tools.addView(reload, dp(48), -1);
        web = new WebView(this);
        layout.addView(web, new LinearLayout.LayoutParams(FILL, 0, 1));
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
                site.setText(URI.create(url).getRawAuthority());
            }
            @Override public void onReceivedError(WebView w, WebResourceRequest req, WebResourceError error) {
                if (req.isForMainFrame()) {
                    note("Seite nicht erreichbar. Prüfe Verbindung, Adresse und Zertifikat.");
                }
            }
            @Override public boolean onRenderProcessGone(WebView w, RenderProcessGoneDetail d) {
                destroyWeb(); finish(); return true;
            }
        });
        web.setWebChromeClient(new InlineVideo());
        web.requestFocus();
        web.loadUrl(entry.toString());
    }

    private void destroyWeb() {
        if (web == null) return;
        ((ViewGroup)web.getParent()).removeView(web);
        web.destroy();
        web = null;
    }

    @Override protected void onPause() { if (web != null) web.onPause(); super.onPause(); }
    @Override protected void onResume() { super.onResume(); if (web != null) web.onResume(); }
    @Override protected void onDestroy() { destroyWeb(); super.onDestroy(); }
}
