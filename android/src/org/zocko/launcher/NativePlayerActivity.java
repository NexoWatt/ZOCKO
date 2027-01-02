package org.zocko.launcher;

import android.app.Activity;
import android.app.ActivityManager;
import android.app.AlertDialog;
import android.app.Application;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.hardware.input.InputManager;
import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioTrack;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.Process;
import android.util.AtomicFile;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.Surface;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.locks.LockSupport;

/** One offline console session per private :retro process. No WebView or external intents. */
public final class NativePlayerActivity extends Activity implements SurfaceHolder.Callback,
        InputManager.InputDeviceListener {
    private static native String nativeOpen(int platform, String library, String game, String system, String save);
    private static native boolean nativeTarget(Surface surface);
    private static native boolean nativeFrame(int buttons, int lx, int ly, int rx, int ry);
    private static native boolean nativePresent();
    private static native int nativeAudio(short[] output);
    private static native int nativeRate();
    private static native double nativeFps();
    private static native boolean nativeOperation(int command);
    private static native boolean nativeCover(int[] pixels);
    private static native void nativeClose();

    private static final AtomicBoolean SESSION = new AtomicBoolean();
    private static final int SAVE_RAM = 0, SAVE = 1, LOAD = 2, COVER = 4;
    private static final int ACCENT = 0xffdfff54, PANEL = 0xe111192a;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final Object display = new Object();
    private final AtomicInteger operation = new AtomicInteger();
    private volatile boolean resumed, paused, closing, ready, stopped;
    private volatile int fps;
    private boolean privateProcess;
    private Surface surface;
    private int generation;
    private Thread worker;
    private NativePad pad;
    private View menu;
    private Button resume, touch;
    private TextView status, loading;
    private File save;
    private String title;

    private boolean inPlayerProcess() {
        String name = getPackageName() + ":retro";
        if (Build.VERSION.SDK_INT >= 28) return name.equals(Application.getProcessName());
        ActivityManager manager = getSystemService(ActivityManager.class);
        List<ActivityManager.RunningAppProcessInfo> processes = manager.getRunningAppProcesses();
        if (processes != null) for (ActivityManager.RunningAppProcessInfo process : processes)
            if (process.pid == Process.myPid()) return name.equals(process.processName);
        return false;
    }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        privateProcess = inPlayerProcess() && SESSION.compareAndSet(false, true);
        if (!privateProcess) { finish(); return; }
        String id = getIntent().getStringExtra("gameId");
        String system = getIntent().getStringExtra("system");
        String path = getIntent().getStringExtra("path");
        title = getIntent().getStringExtra("title");
        if (id == null || !id.matches("[0-9a-f]{64}") || path == null || system == null ||
                !NativeGames.ready(this, system)) { finish(); return; }
        int platform = system.equals("psx") ? 0 : system.equals("ps2") ? 1 : 2;
        File game = new File(path);
        final File assets;
        try {
            File files = getFilesDir().getCanonicalFile();
            assets = new File(files, "retro/system");
            save = new File(files, "retro/saves/" + id);
            String ext = GameLibrary.extension(game.getName());
            File expected = new File(files, "retro/games/" + id + "/game." + ext);
            if (!game.getCanonicalFile().equals(expected) || !game.isFile() ||
                    game.length() <= 0 || game.length() > GameIO.limit(system, ext)) throw new IOException();
            for (File dir : new File[]{assets, save})
                if ((!dir.isDirectory() && !dir.mkdirs()) || !dir.getCanonicalFile().equals(dir))
                    throw new IOException();
        } catch (IOException invalid) {
            failed("Die lokale Spieldatei oder der Speicherordner ist nicht verfügbar.");
            return;
        }
        File lib = new File(getApplicationInfo().nativeLibraryDir, "lib" + NativeGames.core(system) + ".so");
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        immersive();
        setup(platform == 2);
        getSystemService(InputManager.class).registerInputDeviceListener(this, ui);
        worker = new Thread(() -> runGame(platform, lib, game, assets), "ZockoRetro");
        worker.start();
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private void immersive() {
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY |
                View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_FULLSCREEN |
                View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN |
                View.SYSTEM_UI_FLAG_LAYOUT_STABLE);
    }

    private Button button(String text, Runnable click) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextSize(15);
        b.setTextColor(Color.WHITE);
        b.setTypeface(Typeface.DEFAULT_BOLD);
        b.setPadding(dp(16), 0, dp(16), 0);
        b.setOnClickListener(v -> click.run());
        b.setOnFocusChangeListener((v, focused) -> style(b, focused));
        style(b, false);
        return b;
    }

    private void style(Button b, boolean focused) {
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(focused ? ACCENT : 0xe2253046);
        bg.setCornerRadius(dp(20));
        b.setBackground(bg);
        b.setTextColor(focused ? PANEL : Color.WHITE);
    }

    private void row(LinearLayout column, Button... buttons) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        for (Button b : buttons) {
            LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(0, dp(46), 1f);
            params.setMargins(dp(4), dp(4), dp(4), dp(4));
            row.addView(b, params);
        }
        column.addView(row, -1, -2);
    }

    private void setup(boolean n64) {
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.BLACK);
        SurfaceView view = new SurfaceView(this);
        view.getHolder().addCallback(this);
        root.addView(view, -1, -1);
        pad = new NativePad(this, n64);
        root.addView(pad, -1, -1);
        Button pause = button("Ⅱ   Pause", () -> menu(true));
        FrameLayout.LayoutParams top = new FrameLayout.LayoutParams(-2, dp(40), Gravity.TOP | Gravity.CENTER_HORIZONTAL);
        top.topMargin = dp(6);
        root.addView(pause, top);
        loading = new TextView(this);
        loading.setText("GALAXIO OS   /   Spiel startet …");
        loading.setGravity(Gravity.CENTER);
        loading.setTextColor(ACCENT);
        loading.setBackgroundColor(PANEL);
        loading.setTextSize(18);
        root.addView(loading, -1, -1);

        FrameLayout overlay = new FrameLayout(this);
        overlay.setBackgroundColor(0xe7090f1c);
        overlay.setClickable(true);
        ScrollView scroll = new ScrollView(this);
        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        column.setPadding(dp(8), dp(12), dp(8), dp(12));
        status = new TextView(this);
        status.setTextColor(ACCENT);
        status.setTextSize(18);
        status.setGravity(Gravity.CENTER);
        status.setPadding(0, 0, 0, dp(10));
        column.addView(status, -1, -2);
        resume = button("Weiterspielen", () -> menu(false));
        touch = button("Touch ausblenden", () -> {
            pad.toggle();
            touch.setText(pad.showing() ? "Touch ausblenden" : "Touch anzeigen");
        });
        row(column, resume);
        row(column, button("Speichern", () -> request(SAVE)), button("Laden", () -> request(LOAD)));
        row(column, button("Titelbild setzen", () -> request(COVER)), touch);
        row(column, button("Zurück zu GALAXIO OS", this::quit));
        scroll.addView(column, -1, -2);
        int width = Math.min(getResources().getDisplayMetrics().widthPixels, dp(500));
        overlay.addView(scroll, new FrameLayout.LayoutParams(width, -2, Gravity.CENTER));
        menu = overlay;
        menu.setVisibility(View.GONE);
        root.addView(menu, -1, -1);
        setContentView(root);
    }

    private void menu(boolean show) {
        if (menu == null || closing || !ready || operation.get() != 0) return;
        pad.clear();
        paused = show;
        menu.setVisibility(show ? View.VISIBLE : View.GONE);
        if (show) {
            status.setText(title + "   ·   " + fps + " FPS");
            resume.requestFocus();
        } else immersive();
        wake();
    }

    private void request(int command) {
        if (!paused || !ready || !operation.compareAndSet(0, command)) return;
        status.setText("Bitte warten …");
        wake();
    }

    private void command(int op) {
        boolean ok = op == COVER ? cover(false) : nativeOperation(op);
        String note;
        if (op == COVER) note = ok ? "Titelbild gespeichert" : "Kein Titelbild verfügbar";
        else if (op == SAVE) note = ok ? "Spielstand gespeichert" : "Speichern nicht möglich";
        else note = ok ? "Spielstand geladen" : "Kein kompatibler Spielstand";
        operation.set(0);
        ui.post(() -> {
            if (closing) return;
            status.setText(note);
            if (op == LOAD && ok) menu(false);
        });
    }

    private boolean cover(boolean automatic) {
        AtomicFile file = new AtomicFile(new File(save, "cover.jpg"));
        if (automatic && file.getBaseFile().isFile()) return true;
        int[] pixels = new int[384 * 288];
        if (!nativeCover(pixels)) return false;
        if (automatic) {
            int contrast = 0;
            for (int color : pixels) if (color != pixels[0]) contrast++;
            if (contrast < pixels.length / 100) return false;
        }
        FileOutputStream out = null;
        Bitmap image = Bitmap.createBitmap(pixels, 384, 288, Bitmap.Config.ARGB_8888);
        try {
            out = file.startWrite();
            if (!image.compress(Bitmap.CompressFormat.JPEG, 82, out)) throw new IOException();
            file.finishWrite(out);
            return true;
        } catch (IOException | RuntimeException error) {
            if (out != null) file.failWrite(out);
            return false;
        } finally { image.recycle(); }
    }

    private static AudioTrack speaker(int rate) {
        try {
            int minimum = AudioTrack.getMinBufferSize(rate, AudioFormat.CHANNEL_OUT_STEREO, AudioFormat.ENCODING_PCM_16BIT);
            if (minimum <= 0) return null;
            return new AudioTrack.Builder().setAudioAttributes(new AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_GAME).setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build())
                    .setAudioFormat(new AudioFormat.Builder().setSampleRate(rate)
                    .setEncoding(AudioFormat.ENCODING_PCM_16BIT).setChannelMask(AudioFormat.CHANNEL_OUT_STEREO).build())
                    .setBufferSizeInBytes(Math.max(minimum, rate / 15 * 4))
                    .setTransferMode(AudioTrack.MODE_STREAM).build();
        } catch (RuntimeException unavailable) { return null; }
    }

    private void runGame(int platform, File library, File game, File assets) {
        boolean linked = false, playing = false;
        AudioTrack track = null;
        int frames = 0, audioRate = 0, target = -1;
        String error = null;
        try {
            System.loadLibrary("zockoretro");
            linked = true;
            error = nativeOpen(platform, library.getPath(), game.getPath(), assets.getPath(), save.getPath());
            if (error != null) return;
            int[] axes = new int[4];
            short[] samples = new short[16384];
            long next = 0, start = System.nanoTime(), flushed = start;
            int presented = 0;
            while (!closing) {
                int op = operation.get();
                if (op != 0) { command(op); continue; }
                boolean blank;
                synchronized (display) {
                    blank = surface == null || !surface.isValid();
                    if (target != generation) {
                        if (!nativeTarget(blank ? null : surface)) throw new IOException();
                        target = generation;
                    }
                }
                if (!resumed || paused || blank) {
                    if (playing) {
                        playing = false;
                        if (track != null) { track.pause(); track.flush(); }
                        nativeAudio(samples);
                        nativeOperation(SAVE_RAM);
                        next = 0;
                    }
                    LockSupport.parkNanos(100_000_000L);
                    continue;
                }
                if (!playing) { playing = true; presented = 0; start = System.nanoTime(); }
                int bits = pad.sample(axes);
                if (!nativeFrame(bits, axes[0], axes[1], axes[2], axes[3])) {
                    error = "Das Spiel wurde beendet.";
                    break;
                }
                synchronized (display) {
                    if (target == generation && surface != null && surface.isValid() && !nativePresent())
                        throw new IOException();
                }
                if (++frames == 1) {
                    ready = true;
                    ui.post(() -> loading.setVisibility(View.GONE));
                }
                int n = nativeAudio(samples);
                int rate = nativeRate();
                if (rate != audioRate) {
                    if (track != null) track.release();
                    audioRate = rate;
                    track = speaker(rate);
                }
                if (n > 0 && track != null) {
                    if (track.getPlayState() != AudioTrack.PLAYSTATE_PLAYING) track.play();
                    track.write(samples, 0, n, AudioTrack.WRITE_NON_BLOCKING);
                }
                long now = System.nanoTime();
                presented++;
                if (now - start >= 1_000_000_000L) {
                    fps = (int)Math.round(presented * 1.0e9 / (now - start));
                    start = now; presented = 0;
                }
                if (now - flushed > 30_000_000_000L) {
                    nativeOperation(SAVE_RAM);
                    flushed = now;
                }
                long period = Math.round(1.0e9 / nativeFps());
                next = next == 0 ? now + period : next + period;
                if (next < now - period) next = now;
                if (next > now) LockSupport.parkNanos(next - now);
            }
            if (frames > 30 && error == null) cover(true);
        } catch (IOException errorSurface) {
            error = "Die Bildausgabe ist nicht verfügbar.";
        } catch (RuntimeException | LinkageError failure) {
            error = "Das Spiel konnte auf diesem Gerät nicht gestartet werden.";
        } finally {
            ready = false;
            if (track != null) track.release();
            if (linked) nativeClose();
            stopped = true;
            final String result = error;
            ui.post(() -> {
                if (isDestroyed()) terminate();
                else if (closing || result == null) finish();
                else failed(result);
            });
        }
    }

    private void failed(String reason) {
        if (isFinishing() || isDestroyed()) return;
        String console = NativeGames.consoleName(getIntent().getStringExtra("system"));
        new AlertDialog.Builder(this).setTitle(console + " · Start nicht möglich").setMessage(reason)
            .setPositiveButton("Zurück", (dialog, which) -> finish())
            .setOnCancelListener(dialog -> finish()).show();
    }

    private void wake() {
        if (worker != null) LockSupport.unpark(worker);
    }

    private void quit() {
        if (closing) return;
        closing = true;
        if (loading != null) { loading.setText("Spiel wird beendet …"); loading.setVisibility(View.VISIBLE); }
        if (menu != null) menu.setVisibility(View.GONE);
        if (worker == null || stopped) finish();
        else {
            wake();
            // A stalled core cannot trap the user in its private activity.
            ui.postDelayed(() -> { if (!stopped) finish(); }, 3500);
        }
    }

    private void terminate() {
        if (privateProcess && isDestroyed()) Process.killProcess(Process.myPid());
    }

    @Override public void surfaceCreated(SurfaceHolder holder) { surfaceChanged(holder, 0, 0, 0); }
    @Override public void surfaceChanged(SurfaceHolder holder, int format, int width, int height) {
        synchronized (display) {
            if (surface != holder.getSurface()) { surface = holder.getSurface(); generation++; }
        }
        wake();
    }
    @Override public void surfaceDestroyed(SurfaceHolder holder) {
        synchronized (display) { surface = null; generation++; }
        wake();
    }

    @Override public boolean dispatchKeyEvent(KeyEvent event) {
        int key = event.getKeyCode();
        if (key == KeyEvent.KEYCODE_BACK || key == KeyEvent.KEYCODE_ESCAPE ||
                key == KeyEvent.KEYCODE_BUTTON_MODE || key == KeyEvent.KEYCODE_MENU) {
            if (event.getAction() == KeyEvent.ACTION_DOWN && event.getRepeatCount() == 0) onBackPressed();
            return true;
        }
        if (paused && key == KeyEvent.KEYCODE_BUTTON_B) {
            if (event.getAction() == KeyEvent.ACTION_UP) menu(false);
            return true;
        }
        if (!paused && pad != null && pad.key(event)) {
            if (pad.menuChord()) menu(true);
            return true;
        }
        return super.dispatchKeyEvent(event);
    }
    @Override public boolean dispatchGenericMotionEvent(MotionEvent event) {
        if (!paused && pad != null && pad.motion(event)) return true;
        return super.dispatchGenericMotionEvent(event);
    }
    @Override public void onBackPressed() {
        if (!ready) quit(); else menu(!paused);
    }
    @Override public void onInputDeviceRemoved(int id) { if (pad != null) pad.clear(); }
    @Override public void onInputDeviceAdded(int id) {}
    @Override public void onInputDeviceChanged(int id) {}
    @Override protected void onResume() {
        super.onResume();
        immersive(); resumed = true; wake();
    }
    @Override protected void onPause() {
        resumed = false;
        if (pad != null) pad.clear();
        wake();
        super.onPause();
    }
    @Override protected void onDestroy() {
        closing = true;
        getSystemService(InputManager.class).unregisterInputDeviceListener(this);
        wake();
        super.onDestroy();
        // This is guarded by the actual process name, never the main launcher.
        ui.postDelayed(this::terminate, worker == null || stopped ? 100 : 3500);
    }
}
