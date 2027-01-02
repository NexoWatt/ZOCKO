package org.zocko.launcher;

import android.app.Activity;
import android.content.ClipData;
import android.content.Intent;
import android.hardware.input.InputManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.Map;
import java.util.UUID;
import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;

/** An offline, single-document UI. Nothing from an incoming Intent is loaded. */
public final class MainActivity extends Activity implements InputManager.InputDeviceListener {
    private static final String INDEX = "https://appassets.androidplatform.net/index.html";
    private static final int PICK_EXTERNAL = 31, PICK_PLAYER = 32, PICK_TREE = 33, SAVE_STARTER = 34, SAVE_STATE = 36, PICK_WINDOWS = 37, PLAY_WINDOWS = 38;
    private boolean preferNative;
    private String activeWin;
    private final AtomicBoolean picking = new AtomicBoolean();
    private final PadState controls = new PadState(this::send);
    final ApkUpdater updates = new ApkUpdater(this);
    private final Map<Integer, String> profiles = new HashMap<>();
    private InputManager devices;
    private boolean pendingTree, pendingExport, pendingWin;
    private byte[] checkpoint;
    private GameLibrary library;
    private String pendingSystem;
    private ValueCallback<Uri[]> playerFiles;
    private String[] accept;
    private boolean multiple;
    private boolean returningToPlayer;
    private WebView ui;
    // The local app bridge reads these flags from WebView's bridge thread.
    private volatile boolean ready;
    private volatile boolean resumed;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        try {
            library = new GameLibrary(this);
            if (state!=null) {
                preferNative=state.getBoolean("preferNative");
                activeWin=state.getString("activeWin");
            }
        } catch (IOException | JSONException brokenCatalog) {
            finish();
            return;
        }
        if (state != null && library.supports(state.getString("pendingSystem"))) {
            pendingSystem = state.getString("pendingSystem");
            picking.set(true);
        }
        if (state != null && state.getBoolean("pendingTree")) {
            pendingTree = true;
            picking.set(true);
        }
        if (state != null && state.getBoolean("pendingExport")) {
            pendingExport = true;
            picking.set(true);
        }
        if (state != null && state.getBoolean("pendingWin")) {
            pendingWin = true;
            picking.set(true);
        }
        devices = getSystemService(InputManager.class);
        ui = new WebView(this);
        ui.setBackgroundColor(0xff0b0b11);
        ui.setOverScrollMode(View.OVER_SCROLL_NEVER);
        ui.setHorizontalScrollBarEnabled(false);
        ui.setVerticalScrollBarEnabled(false);

        WebSettings settings = ui.getSettings();
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setAllowFileAccessFromFileURLs(false);
        settings.setAllowUniversalAccessFromFileURLs(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setBlockNetworkLoads(true);
        settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
        settings.setSupportMultipleWindows(false);
        settings.setJavaScriptCanOpenWindowsAutomatically(false);
        settings.setGeolocationEnabled(false);
        settings.setDomStorageEnabled(true);
        settings.setJavaScriptEnabled(true);
        // The local launcher can enter a game directly from the gamepad.
        settings.setMediaPlaybackRequiresUserGesture(false);

        ui.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                // Native launches leave the WebView. Never navigate this document.
                return true;
            }

            @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                return new WebResourceResponse("text/plain", "UTF-8", 403, "Blocked",
                        null, new ByteArrayInputStream(new byte[0]));
            }

            @Override public void onPageStarted(WebView v, String url, android.graphics.Bitmap icon) {
                ready = false;
            }

            @Override public void onPageFinished(WebView v, String url) {
                ready = v == ui && INDEX.equals(url) && INDEX.equals(v.getUrl());
                if (ready && resumed) { notifyResume(); refreshDownloads(); }
            }

            @Override public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail detail) {
                ready = false;
                detach();
                finish();
                return true;
            }
        });
        ui.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback,
                                                        FileChooserParams params) {
                int mode = params.getMode();
                if (view != ui || !ready || !resumed || !INDEX.equals(view.getUrl())
                        || (mode != FileChooserParams.MODE_OPEN && mode != FileChooserParams.MODE_OPEN_MULTIPLE)
                        || !picking.compareAndSet(false, true)) return false;
                playerFiles = callback;
                accept = params.getAcceptTypes();
                multiple = mode == FileChooserParams.MODE_OPEN_MULTIPLE;
                showPicker(PICK_PLAYER, multiple);
                return true;
            }
        });
        ui.addJavascriptInterface(new Pad(this, library), "Pad");
        setContentView(ui);
        immersive();
        // The entire UI, including fonts, ships in one document. Never request it over HTTPS.
        try (InputStream stream = getAssets().open("index.html");
             ByteArrayOutputStream bytes = new ByteArrayOutputStream()) {
            byte[] buf = new byte[8192];
            int len;
            while ((len = stream.read(buf)) != -1) bytes.write(buf, 0, len);
            String html = new String(bytes.toByteArray(), StandardCharsets.UTF_8);
            ui.loadDataWithBaseURL(INDEX, html, "text/html", "UTF-8", INDEX);
        } catch (IOException missingAsset) {
            finish();
        }
    }

    // Called from the WebView bridge thread. All UI state stays on the main thread.
    boolean pickGames(String system) {
        if (!picking.compareAndSet(false, true)) return false;
        runOnUiThread(() -> {
            pendingSystem = system;
            showPicker(PICK_EXTERNAL, true);
        });
        return true;
    }

    boolean saveCheckpoint(String json) {
        if (json == null || json.length() > 2097152 || !json.startsWith("{")) return false;
        byte[] bytes = json.getBytes(StandardCharsets.UTF_8);
        if (bytes.length > 2097152 || !picking.compareAndSet(false, true)) return false;
        runOnUiThread(() -> {
            checkpoint = bytes;
            showPicker(SAVE_STATE, false);
        });
        return true;
    }

    boolean sdAction(String action) {
        if ("starter".equals(action)) {
            if (!picking.compareAndSet(false, true)) return false;
            runOnUiThread(() -> {
                pendingExport = true;
                showPicker(SAVE_STARTER, false);
            });
            return true;
        }
        boolean choose = "pick".equals(action);
        if (!choose && (!("rescan".equals(action) || "disconnect".equals(action))
                || !library.sd.connected())) return false;
        if (library.sd.busy() || !picking.compareAndSet(false, true)) return false;
        runOnUiThread(() -> {
            if (choose) {
                pendingTree = true;
                showPicker(PICK_TREE, false);
            } else updateTree(action, null);
        });
        return true;
    }

    private void updateTree(String action, Uri tree) {
        pendingTree = false;
        if (!library.sd.begin()) {
            finishPicker(null, "Ordner wird bereits eingelesen.");
            return;
        }
        notifyResume();
        new Thread(() -> {
            String message = library.sd.update(action, tree);
            runOnUiThread(() -> finishPicker(null, message));
        }, "ZockoSd").start();
    }

    boolean winPick(boolean nativeMode) {
        if (!picking.compareAndSet(false, true)) return false;
        runOnUiThread(() -> {
            pendingWin = true;
            preferNative = nativeMode;
            showPicker(PICK_WINDOWS, false);
        });
        return true;
    }

    void winStart(String key, Intent request) {
        activeWin=key;
        startActivityForResult(request, PLAY_WINDOWS);
    }

    void winResult(String message) {
        if (ready && ui!=null && !isDestroyed()) {
            ui.evaluateJavascript("window.padNotice && window.padNotice(" + JSONObject.quote(message) + ")", null);
            notifyResume();
        }
    }

    void winDone(String message) { finishPicker(null, message); }

    private void showPicker(int code, boolean many) {
        if (ready && resumed && ui != null && INDEX.equals(ui.getUrl())) {
            // ROM extensions often have no registered MIME type. Validate the returned
            // metadata against the trusted catalog instead of trusting the picker filter.
            Intent select;
            if (code == SAVE_STATE) {
                select = new Intent(Intent.ACTION_CREATE_DOCUMENT)
                        .addCategory(Intent.CATEGORY_OPENABLE).setType("application/octet-stream")
                        .putExtra(Intent.EXTRA_TITLE, "GALAXIO-Spielstand.zsave")
                        .addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
            } else if (code == SAVE_STARTER) {
                select = new Intent(Intent.ACTION_CREATE_DOCUMENT)
                        .addCategory(Intent.CATEGORY_OPENABLE).setType("application/zip")
                        .putExtra(Intent.EXTRA_TITLE, "ZOCKO-SD-0.12.54.zip")
                        .addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
            } else if (code == PICK_TREE) {
                select = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE)
                        .addFlags(Intent.FLAG_GRANT_PREFIX_URI_PERMISSION);
            } else {
                select = new Intent(Intent.ACTION_OPEN_DOCUMENT)
                        .addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
                        .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, many);
                if (code == PICK_PLAYER) {
                    Set<String> images = CoverFiles.requested(accept);
                    if (!images.isEmpty()) select.setType("image/*")
                            .putExtra(Intent.EXTRA_MIME_TYPES, images.toArray(new String[0]))
                            .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, false);
                }
            }
            if (code != SAVE_STARTER && code != SAVE_STATE) {
                select.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                if (code != PICK_PLAYER && code != PICK_WINDOWS) select.addFlags(Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
            }
            try {
                startActivityForResult(select, code);
                return;
            } catch (RuntimeException unavailable) { /* Report and release the pending request. */ }
        }
        finishPicker(null, "Dateiauswahl konnte nicht geöffnet werden.");
    }

    @Override protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        out.putBoolean("preferNative",preferNative);
        out.putString("activeWin",activeWin);
        out.putBoolean("pendingWin", pendingWin);
        out.putBoolean("pendingTree", pendingTree);
        out.putBoolean("pendingExport", pendingExport);
        if (pendingSystem != null) out.putString("pendingSystem", pendingSystem);
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == BrowserActivity.REQUEST) return; // the service reports completed transfers
        if (request == PLAY_WINDOWS) {
            WinLibrary.rescan(this, activeWin, false);
            activeWin=null;
            return;
        }
        if (request == PICK_WINDOWS && pendingWin) {
            pendingWin = false;
            Uri target = result == RESULT_OK && data != null ? data.getData() : null;
            if (target != null && "content".equals(target.getScheme())) WinLibrary.add(this, target, preferNative);
            else finishPicker(null, null);
            return;
        }
        if (request == SAVE_STATE) {
            byte[] dataCopy = checkpoint;
            checkpoint = null;
            Uri target = result == RESULT_OK && data != null ? data.getData() : null;
            if (dataCopy == null || target == null || !"content".equals(target.getScheme())) {
                finishPicker(null, "Export abgebrochen.");
                return;
            }
            new Thread(() -> {
                try (OutputStream out = getContentResolver().openOutputStream(target, "wt")) {
                    if (out == null) throw new IOException("Kein Ziel");
                    out.write(dataCopy);
                } catch (IOException | RuntimeException error) {
                    runOnUiThread(() -> finishPicker(null, "Export fehlgeschlagen."));
                    return;
                }
                runOnUiThread(() -> finishPicker(null, "Spielstand exportiert."));
            }, "ZockoSave").start();
            return;
        }
        if (request == SAVE_STARTER && pendingExport) {
            pendingExport = false;
            Uri target = result == RESULT_OK && data != null ? data.getData() : null;
            if (target == null || !"content".equals(target.getScheme())) {
                finishPicker(null, null);
                return;
            }
            // No destination or file contents come from the web view.
            new Thread(() -> {
                try (InputStream source = getAssets().open("starter.zip");
                     OutputStream out = getContentResolver().openOutputStream(target, "wt")) {
                    if (out == null) throw new IOException("Kein Ziel");
                    byte[] buffer = new byte[8192];
                    int count;
                    while ((count = source.read(buffer)) != -1) out.write(buffer, 0, count);
                } catch (IOException | RuntimeException error) {
                    runOnUiThread(() -> finishPicker(null, "Speichern fehlgeschlagen."));
                    return;
                }
                runOnUiThread(() -> finishPicker(null, "ZIP gespeichert. Entpacke sie und wähle ZOCKO/ROMs."));
            }, "ZockoStarter").start();
            return;
        }
        if (request == PICK_TREE && pendingTree) {
            if (result == RESULT_OK && data != null && data.getData() != null) {
                updateTree("pick", data.getData());
            } else finishPicker(null, null);
            return;
        }
        if (!(request == PICK_EXTERNAL && pendingSystem != null)
                && !(request == PICK_PLAYER && playerFiles != null)) return;
        returningToPlayer = request == PICK_PLAYER && !resumed;
        if (result != RESULT_OK || data == null) {
            finishPicker(null, null);
            return;
        }
        Set<Uri> uris = new LinkedHashSet<>();
        if (data.getData() != null) uris.add(data.getData());
        ClipData clips = data.getClipData();
        if (clips != null) {
            for (int i = 0; i < clips.getItemCount(); i++) {
                Uri uri = clips.getItemAt(i).getUri();
                if (uri != null) uris.add(uri);
            }
        }
        String system = pendingSystem;
        pendingSystem = null;
        String[] types = accept;
        boolean many = multiple;
        // A documents provider can be remote or backed by slow storage.
        new Thread(() -> {
            if (request == PICK_EXTERNAL) {
                String note = library.remember(uris, system);
                runOnUiThread(() -> finishPicker(null, note));
            } else {
                Uri[] selected = library.forPlayer(uris, types, many);
                String hint = CoverFiles.requested(types).isEmpty()
                        ? "Wähle eine passende Spieldatei aus." : "Wähle ein PNG-, JPEG- oder WebP-Bild bis 2 MB.";
                runOnUiThread(() -> finishPicker(selected, selected == null
                        ? hint : null));
            }
        }, "ZockoImport").start();
    }

    private void finishPicker(Uri[] selection, String message) {
        ValueCallback<Uri[]> callback = playerFiles;
        playerFiles = null;
        checkpoint = null;
        pendingWin = false;
        pendingExport = false;
        pendingTree = false;
        pendingSystem = null;
        accept = null;
        picking.set(false);
        if (ui != null) ui.post(this::refreshDownloads);
        if (callback != null) callback.onReceiveValue(selection);
        if (ui == null || !ready || message == null) return;
        ui.evaluateJavascript("window.padNotice && window.padNotice(" + JSONObject.quote(message) + ")", null);
        if (callback == null) notifyResume();
    }

    private void immersive() {
        if (Build.VERSION.SDK_INT >= 30) {
            WindowInsetsController c = getWindow().getInsetsController();
            if (c != null) {
                c.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
                c.hide(WindowInsets.Type.systemBars());
            }
        } else {
            getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY |
                    View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION |
                    View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN |
                    View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
        }
    }

    @Override public void onWindowFocusChanged(boolean focused) {
        super.onWindowFocusChanged(focused);
        if (focused) immersive();
    }

    void refreshDownloads() {
        if (resumed && ready && library != null && !picking.get() && playerFiles == null
                && BrowserDownloadService.changed && (!library.sd.connected() || sdAction("rescan"))) {
            BrowserDownloadService.changed = false;
        }
    }

    private void notifyResume() {
        if (ready && ui != null) ui.evaluateJavascript("window.padResume && window.padResume()", null);
    }

    // Never call WebView.getUrl() from the bridge thread. The UI thread
    // checks the single offline document before publishing ready.
    boolean foregroundLauncher() {
        return ready && resumed && !isFinishing() && !isDestroyed();
    }

    // Called on the UI thread. Only the local, foreground document may request an update.
    boolean canUpdate() {
        return ready && resumed && ui != null && !isFinishing() && !isDestroyed()
                && INDEX.equals(ui.getUrl());
    }

    void probeResult(org.json.JSONArray values) {
        if (canUpdate()) ui.evaluateJavascript("window.ZockoQuality?.probeResult(" + values + ")", null);
    }

    void updateResult(JSONObject result) {
        if (ready && ui != null && INDEX.equals(ui.getUrl()) && !isFinishing())
            ui.evaluateJavascript("window.padUpdate && window.padUpdate(" + result + ")", null);
    }

    @Override protected void onResume() {
        super.onResume();
        resumed = true;
        BrowserDownloadService.listener = this;
        if (devices != null) devices.registerInputDeviceListener(this, null);
        if (ui != null) ui.onResume();
        if (ready && ui != null) {
            // A controller could have been unplugged while another app was running.
            if (devices != null) for (int id : new LinkedHashSet<>(profiles.keySet())) {
                if (devices.getInputDevice(id) == null || !profiles.get(id).equals(profileName(id)))
                    onInputDeviceRemoved(id);
            }
            ui.evaluateJavascript("window.dispatchEvent(new Event('focus'))", null);
        }
        // The HTML file input already owns its callback. Do not rebuild its UI on return.
        if (!returningToPlayer && playerFiles == null && !picking.get()) notifyResume();
        returningToPlayer = false;
        refreshDownloads();
    }

    @Override protected void onPause() {
        if (devices != null) devices.unregisterInputDeviceListener(this);
        controls.releaseAll();
        if (ui != null) {
            ui.removeCallbacks(flushAxes);
            if (ready) ui.evaluateJavascript("window.dispatchEvent(new Event('blur'))", null);
        }
        axesPosted = false;
        resumed = false;
        if (BrowserDownloadService.listener == this) BrowserDownloadService.listener = null;
        if (ui != null) ui.onPause();
        super.onPause();
    }

    private void detach() {
        if (ui == null) return;
        ready = false;
        if (playerFiles != null) {
            playerFiles.onReceiveValue(null);
            playerFiles = null;
        }
        if (ui.getParent() instanceof ViewGroup) ((ViewGroup)ui.getParent()).removeView(ui);
        ui.destroy();
        ui = null;
    }

    @Override protected void onDestroy() {
        detach();
        super.onDestroy();
    }

    @Override public void onInputDeviceRemoved(int id) {
        controls.releaseDevice(id);
        String old = profiles.remove(id);
        if (old != null && ready && ui != null)
            ui.evaluateJavascript("window.padRelease && window.padRelease(" + JSONObject.quote(old) + ")", null);
    }
    @Override public void onInputDeviceChanged(int id) { onInputDeviceRemoved(id); }
    @Override public void onInputDeviceAdded(int id) { }

    // Keep saved bindings stable. The temporary suffix distinguishes two identical pads.
    private String profileName(int device) {
        InputDevice input = devices == null ? null : devices.getInputDevice(device);
        String descriptor = input == null ? "unknown-" + device : input.getDescriptor();
        return "android:" + UUID.nameUUIDFromBytes(descriptor.getBytes(StandardCharsets.UTF_8)) + "#" + device;
    }

    private String profile(int device) {
        String profile = profiles.get(device);
        if (profile == null) {
            profile = profileName(device);
            profiles.put(device, profile);
        }
        return JSONObject.quote(profile);
    }

    private void send(int device, String key, boolean pressed) {
        if (!ready || !resumed || ui == null) return;
        String fn = pressed ? "window.padKey" : "window.padKeyUp";
        ui.evaluateJavascript(fn + " && " + fn + "(" + JSONObject.quote(key)
                + "," + profile(device) + ")", null);
    }

    private boolean axesPosted;
    private final Runnable flushAxes = () -> {
        axesPosted = false;
        if (!ready || !resumed || ui == null) return;
        controls.flush((id, axes) -> ui.evaluateJavascript(
                "window.padAxes && window.padAxes(" + profile(id) + "," + java.util.Arrays.toString(axes) + ")", null));
    };

    @Override public void onBackPressed() {
        if (ready && ui != null) {
            ui.evaluateJavascript("window.padBack ? window.padBack() : (window.padKey && window.padKey('b'))", null);
        } else finish();
    }

    @Override public boolean dispatchKeyEvent(KeyEvent event) {
        int code = event.getKeyCode();
        boolean pad = event.isFromSource(InputDevice.SOURCE_GAMEPAD)
                || event.isFromSource(InputDevice.SOURCE_JOYSTICK);
        String key;
        boolean arrow = false;
        switch (code) {
            case KeyEvent.KEYCODE_DPAD_UP: key = "up"; arrow = true; break;
            case KeyEvent.KEYCODE_DPAD_DOWN: key = "down"; arrow = true; break;
            case KeyEvent.KEYCODE_DPAD_LEFT: key = "left"; arrow = true; break;
            case KeyEvent.KEYCODE_DPAD_RIGHT: key = "right"; arrow = true; break;
            case KeyEvent.KEYCODE_DPAD_CENTER:
            case KeyEvent.KEYCODE_BUTTON_A: key = "a"; break;
            case KeyEvent.KEYCODE_BACK:
                if (!pad) {
                    if (event.getAction() == KeyEvent.ACTION_DOWN && event.getRepeatCount() == 0) onBackPressed();
                    return true;
                }
                key = "b";
                break;
            case KeyEvent.KEYCODE_BUTTON_B: key = "b"; break;
            case KeyEvent.KEYCODE_BUTTON_X: key = "x"; break;
            case KeyEvent.KEYCODE_BUTTON_Y: key = "y"; break;
            case KeyEvent.KEYCODE_BUTTON_L1: key = "l"; break;
            case KeyEvent.KEYCODE_BUTTON_R1: key = "r"; break;
            case KeyEvent.KEYCODE_BUTTON_L2: key = "lt"; break;
            case KeyEvent.KEYCODE_BUTTON_R2: key = "rt"; break;
            case KeyEvent.KEYCODE_BUTTON_THUMBL: key = "ls"; break;
            case KeyEvent.KEYCODE_BUTTON_THUMBR: key = "rs"; break;
            case KeyEvent.KEYCODE_BUTTON_START: key = "start"; break;
            case KeyEvent.KEYCODE_BUTTON_SELECT: key = "select"; break;
            default:
                if (code < KeyEvent.KEYCODE_BUTTON_1 || code > KeyEvent.KEYCODE_BUTTON_16)
                    return super.dispatchKeyEvent(event);
                key = "btn" + (1 + code - KeyEvent.KEYCODE_BUTTON_1);
        }
        if (arrow && !pad && !event.isFromSource(InputDevice.SOURCE_DPAD)
                && event.isFromSource(InputDevice.SOURCE_KEYBOARD)) return super.dispatchKeyEvent(event);
        if (ready && resumed && (event.getAction() == KeyEvent.ACTION_DOWN ||
                event.getAction() == KeyEvent.ACTION_UP)) {
            controls.button(event.getDeviceId(), code, key, event.getAction() == KeyEvent.ACTION_DOWN);
        }
        return true;
    }

    private float axis(MotionEvent event, int axis, String negative, String positive) {
        float value = event.getAxisValue(axis);
        controls.axis(event.getDeviceId(), axis, value, negative, positive);
        return value;
    }

    @Override public boolean dispatchGenericMotionEvent(MotionEvent e) {
        if ((!e.isFromSource(InputDevice.SOURCE_JOYSTICK) && !e.isFromSource(InputDevice.SOURCE_GAMEPAD))
                || e.getActionMasked() != MotionEvent.ACTION_MOVE || !ready || !resumed)
            return super.dispatchGenericMotionEvent(e);
        axis(e, MotionEvent.AXIS_HAT_X, "left", "right");
        axis(e, MotionEvent.AXIS_HAT_Y, "up", "down");
        float lx = axis(e, MotionEvent.AXIS_X, "left", "right");
        float ly = axis(e, MotionEvent.AXIS_Y, "up", "down");
        InputDevice device = e.getDevice();
        boolean alternate = device != null && device.getMotionRange(MotionEvent.AXIS_Z) == null
                && device.getMotionRange(MotionEvent.AXIS_RZ) == null
                && device.getMotionRange(MotionEvent.AXIS_RX) != null
                && device.getMotionRange(MotionEvent.AXIS_RY) != null;
        float rx = axis(e, alternate ? MotionEvent.AXIS_RX : MotionEvent.AXIS_Z, "axis2-", "axis2+");
        float ry = axis(e, alternate ? MotionEvent.AXIS_RY : MotionEvent.AXIS_RZ, "axis3-", "axis3+");
        float lt = Math.max(axis(e, MotionEvent.AXIS_LTRIGGER, null, "lt"),
                axis(e, MotionEvent.AXIS_BRAKE, null, "lt"));
        float rt = Math.max(axis(e, MotionEvent.AXIS_RTRIGGER, null, "rt"),
                axis(e, MotionEvent.AXIS_GAS, null, "rt"));
        controls.sample(e.getDeviceId(), lx, ly, rx, ry, lt, rt);
        if (!axesPosted && ui != null) {
            axesPosted = true;
            ui.postOnAnimation(flushAxes);
        }
        return true;
    }
}
