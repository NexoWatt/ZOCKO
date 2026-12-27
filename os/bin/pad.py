"""Global jump back to ZOCKO. Observe only joystick devices (never keyboards)."""
import glob,os,struct,selectors,subprocess,time
s=selectors.DefaultSelector()
held={}
# Linux evdev gamepad codes for LB, RB and Start.
chord={310,311,315}
while True:
    for dev in glob.glob('/dev/input/by-id/*-event-joystick')+glob.glob('/dev/input/by-path/*-event-joystick'):
        name=os.path.realpath(dev)
        if name in held:continue
        try:
            fd=os.open(name,os.O_NONBLOCK|os.O_RDONLY)
            s.register(fd,selectors.EVENT_READ,name)
        except OSError:continue
        held[name]=set()
    for key,_ in s.select(1):
        try:
            data=os.read(key.fd,24*128)
            if not data:raise OSError()
            for _,_,typ,code,v in struct.iter_unpack('llHHi',data):
                if typ!=1 or code not in chord:continue
                if v:held[key.data].add(code)
                else:held[key.data].discard(code)
                if v==1 and held[key.data]==chord:
                    subprocess.run(['xdotool','key','super+z'],timeout=3,check=False)
                    held[key.data].clear()
        except (OSError,subprocess.TimeoutExpired):
            s.unregister(key.fd)
            os.close(key.fd)
            held.pop(key.data,None)
