package org.zocko.launcher;

import android.content.ContentResolver;
import android.content.res.AssetFileDescriptor;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.net.Uri;
import android.os.CancellationSignal;
import android.util.Base64;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.Future;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

/** Bounded, lazy local artwork. Nothing from a provider is sent to the UI verbatim. */
final class RomCover {
    private static final int MB = 1024 * 1024;
    private static final ThreadPoolExecutor worker = new ThreadPoolExecutor(0, 1, 15, TimeUnit.SECONDS,
            new ArrayBlockingQueue<>(1), task -> new Thread(task, "ZockoCover"));

    // Some SAF providers block even when the device is unplugged. Limit both the
    // synchronous bridge wait and work accumulating behind an unresponsive provider.
    static String request(SdLibrary sd, String id) {
        if (id == null || id.length() != 40 || !id.startsWith("rom:")) return "";
        CancellationSignal signal = new CancellationSignal();
        Future<String> job;
        try {
            job = worker.submit(() -> sd.readCover(id, signal));
        } catch (RejectedExecutionException full) {
            return "";
        }
        try {
            return job.get(180, TimeUnit.MILLISECONDS);
        } catch (ExecutionException unavailable) {
            return "";
        } catch (InterruptedException | TimeoutException slow) {
            if (slow instanceof InterruptedException) Thread.currentThread().interrupt();
            job.cancel(true);
            new Thread(signal::cancel, "ZockoCancelCover").start();
            return "";
        }
    }

    /** Also validate the temporary artwork picker before returning a content URI. */
    static String read(ContentResolver resolver, Uri uri, String mime, CancellationSignal signal,
                       boolean checkOnly) throws IOException {
        if (mime == null || !ContentResolver.SCHEME_CONTENT.equals(uri.getScheme())) return "";
        // The manual picker goes through the same limits as design/rom-art.js.
        // Sidecars can be larger because Android downsamples them before transfer.
        int maxBytes = (checkOnly ? 2 : 4) * MB;
        byte[] bytes;
        int used = 0;
        try (AssetFileDescriptor fd = resolver.openAssetFileDescriptor(uri, "r", signal)) {
            if (fd == null) return "";
            long length = fd.getLength();
            if (length == 0 || length > maxBytes) return "";
            bytes = new byte[length < 0 ? maxBytes : (int) length];
            try (InputStream input = fd.createInputStream()) {
                while (used < bytes.length) {
                    signal.throwIfCanceled();
                    int n = input.read(bytes, used, Math.min(16384, bytes.length - used));
                    if (n < 0) break;
                    if (n == 0) return "";
                    used += n;
                }
                if (used == 0 || (length >= 0 && used != length)
                        || (used == bytes.length && input.read() != -1)) return "";
            }
        }
        signal.throwIfCanceled();
        BitmapFactory.Options options = new BitmapFactory.Options();
        options.inJustDecodeBounds = true;
        BitmapFactory.decodeByteArray(bytes, 0, used, options);
        int sample = CoverFiles.sample(options.outWidth, options.outHeight);
        if (sample == 0 || !mime.equals(options.outMimeType)) return "";
        if (checkOnly) return options.outWidth <= 4096 && options.outHeight <= 4096
                && (long) options.outWidth * options.outHeight <= 8388608 ? mime : "";
        options.inJustDecodeBounds = false;
        options.inSampleSize = sample;
        Bitmap picture = BitmapFactory.decodeByteArray(bytes, 0, used, options);
        if (picture == null) return "";
        try {
            signal.throwIfCanceled();
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            if (!picture.compress(Bitmap.CompressFormat.JPEG, 82, out)) return "";
            if (out.size() > 128 * 1024) {
                out.reset();
                if (!picture.compress(Bitmap.CompressFormat.JPEG, 60, out) || out.size() > 128 * 1024)
                    return "";
            }
            return "data:image/jpeg;base64," + Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP);
        } finally {
            picture.recycle();
        }
    }
}
