"""Limit pinned Winlator sources to its X11 renderer, input, SHM and ALSA components."""
from pathlib import Path
import os
import re
import subprocess


def adapt(name, data):
    data = re.sub(r'^import (?:androidx\.annotation\..*|androidx.core.graphics.ColorUtils|com.winlator.(?:R|XServerDisplayActivity|contentdialog\..*|winhandler\..*|inputcontrols.ExternalController|core.(?:AppUtils|FileUtils|ImageUtils)));\s*$', '', data, flags=re.M)
    data = re.sub(r'@(NonNull|Nullable|Keep)\b', '', data)
    data = data.replace('androidx.collection.Array', 'android.util.Array')
    data = data.replace('androidx.preference.PreferenceManager', 'android.preference.PreferenceManager')
    if name == 'XServer.java':
        data = data.replace('XServerDisplayActivity', 'android.app.Activity')
        data = re.sub(r'    private WinHandler winHandler;', '', data)
        data = re.sub(r'    public WinHandler getWinHandler.*?    public SHMSegmentManager', '    public SHMSegmentManager', data, flags=re.S)
        data = re.sub(r'        DebugDialog debugDialog.*?\n    }', '        android.util.Log.d("ZockoX", line);\n    }', data, flags=re.S)
    elif name == 'DrawRequests.java':
        data = re.sub(r'            if \(srcDrawableId != client.xServer.activity.frameRatingWindowId\).*?\n            }', '', data, flags=re.S)
    elif name == 'InputDeviceManager.java':
        # No WinHandler agent or guest DLL is needed for absolute X11 pointer input.
        data = re.sub(r'        if \(xServer.isRelativeMouseMovement\(\)\) \{\s*WinHandler.*?\n        else \{', '        {', data, flags=re.S)
    elif name == 'DesktopHelper.java':
        data = re.sub(r'        WinHandler winHandler.*?\n    }', '''        xServer.windowManager.setFocus(window, WindowManager.FocusRevertTo.POINTER_ROOT);
    }''', data, flags=re.S)
    elif name == 'Keyboard.java':
        data = data.replace('ExternalController.isGameController(event.getDevice())', 'event.isFromSource(android.view.InputDevice.SOURCE_GAMEPAD)')
        data = data.replace('AppUtils.runDelayed(', 'new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(')
    elif name == 'UnixSocketConfig.java':
        data = re.sub(r'        String dirname = FileUtils.*?socketFile.delete\(\);', '''        socketFile.getParentFile().mkdirs();
        socketFile.delete();''', data, flags=re.S)
    elif name == 'ALSAClient.java':
        data = data.replace('AudioDriverConfigDialog.DEFAULT_LATENCY_MILLIS', '64').replace('AudioDriverConfigDialog.DEFAULT_VOLUME', '1f')
    elif name == 'ALSAServerComponent.java':
        data = data.replace('        ALSAClient.assignFramesPerBuffer(environment.getContext());', '')
    elif name == 'EnvironmentComponent.java':
        data = data.replace('    protected XEnvironment environment;', '')
    elif name == 'GLRenderer.java':
        data = data.replace('ColorUtils.calculateLuminance(cursorColor)', 'android.graphics.Color.luminance(cursorColor | 0xff000000)')
        data = data.replace('ImageUtils.getScaledSize(drawable.width, drawable.height, 0, 256)', 'new int[]{Math.max(1, drawable.width * 256 / drawable.height),256}')
        data = data.replace('Bitmap bitmap = BitmapFactory.decodeResource(context.getResources(), R.drawable.cursor, options);', '''Bitmap bitmap = Bitmap.createBitmap(20, 20, Bitmap.Config.ARGB_8888);
        android.graphics.Canvas c = new android.graphics.Canvas(bitmap);
        android.graphics.Paint ink = new android.graphics.Paint();
        android.graphics.Path arrow = new android.graphics.Path();
        arrow.moveTo(1, 1); arrow.lineTo(1, 17); arrow.lineTo(6, 12); arrow.lineTo(15, 11); arrow.close();
        ink.setColor(0xffffffff); c.drawPath(arrow, ink);
        ink.setStyle(android.graphics.Paint.Style.STROKE); ink.setColor(0xff000000); c.drawPath(arrow, ink);''')
    elif name == 'KeyValueSet.java':
        data = data.replace('StringUtils.replace(data, range[0], range[1], key+"="+value)', 'data.substring(0,range[0]) + key + "=" + value + data.substring(range[1])')
    elif name == 'StringUtils.java':
        start = data.index('    public static String fromANSIString(byte[] bytes, Charset charset)')
        data = 'package com.winlator.core;\nimport java.nio.charset.Charset;\npublic class StringUtils {\n' + data[start:data.index('\n    }', start)] + '\n    }\n}\n'
    return '// Winlator 11.3 / LGPL-2.1 / adapted for ZOCKO 2026-12-26. See windows64/server.py.\n' + data


def build(src, target):
    base = src / 'app/src/main'
    java = base / 'java/com/winlator'
    for path in java.rglob('*.java'):
        rel = path.relative_to(java).as_posix()
        if not re.fullmatch(r'(?:(?:xserver|xconnector|renderer|math|alsaserver|sysvshm)/.*|xenvironment/(?:EnvironmentComponent|components/(?:ALSAServerComponent|SysVSharedMemoryComponent|XServerComponent))|core/(?:ArrayUtils|Bitmask|Callback|CursorLocker|GPUHelper|KeyValueSet|StringUtils)|widget/XServerView)\.java', rel):
            continue
        dest = target / 'java/com/winlator' / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(adapt(path.name, path.read_text()))

    ndk = Path(os.environ['ANDROID_NDK_HOME'])
    clang = next(ndk.glob('toolchains/llvm/prebuilt/*/bin/aarch64-linux-android26-clang'))
    cpp = base / 'cpp/winlator'
    out = target / 'lib/arm64-v8a/libwinlator.so'
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(clang), '-include','time.h','-O2', '-shared', '-fPIC', '-Wl,-z,max-page-size=16384',
                    '-Wl,--no-undefined', '-Wl,-soname,libwinlator.so', '-I' + str(cpp/'include'),
                    *(str(c) for c in sorted((cpp/'src').glob('*.c')) if c.name!='wine_registry_editor.c'),
                    '-llog','-landroid','-ljnigraphics','-lEGL','-lGLESv2','-lGLESv3','-lm','-o',str(out)], check=True)
