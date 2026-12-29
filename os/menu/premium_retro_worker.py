"""One disposable, software-only libretro instance for an approved local game.

The launcher verifies the installed core, stages the game (and optional BIOS)
in a fresh private directory and passes one connected Unix socket. No other
launcher API, game library, frontend input driver or cloud client is exposed.
"""
import ctypes as C
import errno
import os
import resource
import socket
import stat
import struct
import sys


CORES = {"bsnes", "mednafen_snes", "mednafen_psx", "pcsx_rearmed", "mupen64plus_next"}
N64 = "mupen64plus_next"
FORMATS = {0: 2, 1: 4, 2: 2}
AUDIO_MAX = 4096
MAX_ROM_DATA = 128 << 20
FRAME = struct.Struct("<6I")
PADS = struct.Struct("<4H")
SAMPLE = struct.Struct("<hh")
# Index by libretro RetroPad ID: B, Y, Select, Start, Up, Down, Left,
# Right, A, X, L, R, L2, R2. The wire begins with A, B and uses X, Y.
BITS = (1, 9, 2, 3, 4, 5, 6, 7, 0, 8, 10, 11, 12, 13)
OPTIONS = {
    b"mupen64plus-rdp-plugin": b"angrylion",
    b"mupen64plus-rsp-plugin": b"cxd4",
    b"mupen64plus-cpucore": b"cached_interpreter",
    b"mupen64plus-angrylion-multithread": b"1",
    b"mupen64plus-ThreadedRenderer": b"False",
    b"mupen64plus-43screensize": b"320x240",
    b"pcsx_rearmed_bios": b"auto",
    b"pcsx_rearmed_multitap": b"disabled",
    b"pcsx_rearmed_neon_enhancement_enable": b"disabled",
    b"bsnes_mode7_scale": b"1",
    b"bsnes_run_ahead_frames": b"OFF",
}
UINT, PTR, BOOL, SIZE = C.c_uint, C.c_void_p, C.c_bool, C.c_size_t
STRING, SHORT = C.c_char_p, C.c_int16
ENV = C.CFUNCTYPE(BOOL, UINT, PTR)
VIDEO = C.CFUNCTYPE(None, PTR, UINT, UINT, SIZE)
AUDIO = C.CFUNCTYPE(None, SHORT, SHORT)
BATCH = C.CFUNCTYPE(SIZE, PTR, SIZE)
POLL = C.CFUNCTYPE(None)
INPUT = C.CFUNCTYPE(SHORT, UINT, UINT, UINT, UINT)
LOG = C.CFUNCTYPE(None, C.c_int, PTR)


class Info(C.Structure):
    _fields_ = [('name', STRING), ('version', STRING), ('extensions', STRING),
                ('fullpath', BOOL), ('no_extract', BOOL)]


class Game(C.Structure):
    _fields_ = [('path', STRING), ('data', PTR), ('size', SIZE), ('meta', STRING)]


class Variable(C.Structure):
    _fields_ = [('key', STRING), ('value', STRING)]


class AV(C.Structure):
    # retro_game_geometry followed by the naturally aligned retro_system_timing.
    _fields_ = [('width', UINT), ('height', UINT), ('max_width', UINT), ('max_height', UINT),
                ('aspect', C.c_float), ('fps', C.c_double), ('sample_rate', C.c_double)]


def require(condition):
    if not condition:
        raise ValueError('unsupported worker configuration')


def limits():
    for key, limit in ((resource.RLIMIT_AS, 2 << 30), (resource.RLIMIT_NOFILE, 64),
                       (resource.RLIMIT_NPROC, 512),
                       (resource.RLIMIT_FSIZE, 32 << 20), (resource.RLIMIT_CORE, 0)):
        old = resource.getrlimit(key)[0]
        if old != resource.RLIM_INFINITY:
            limit = min(old, limit)
        resource.setrlimit(key, (limit, limit))


def landlock(libc, directory, saves):
    # Linux x86_64 and aarch64. ABI 3 adds truncate. On older kernels only
    # memory-backed cores may run, with all file opens denied by seccomp.
    if libc.syscall(444, None, 0, 1) < 3:
        return False
    access = C.c_uint64((1 << 15) - 1)
    rules = libc.syscall(444, C.byref(access), C.sizeof(access), 0)
    require(rules >= 0)
    try:
        read = (1 << 2) | (1 << 3)
        writable = read | (1 << 1) | (1 << 4) | (1 << 5) | (1 << 7) | (1 << 8) | (1 << 14)
        for root, mask in ((directory, read), (saves, writable)):
            fd = os.open(root, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                # struct landlock_path_beneath_attr is packed.
                attr = C.create_string_buffer(struct.pack('=Qi', mask, fd))
                require(libc.syscall(445, rules, 1, C.byref(attr), 0) == 0)
            finally:
                os.close(fd)
        require(libc.syscall(446, rules, 0) == 0)
    finally:
        os.close(rules)
    return True


def restrict(directory, saves):
    # Load trusted runtime dependencies before locking the only worker thread.
    libc = C.CDLL(None)
    filt = C.CDLL('libseccomp.so.2')
    require(libc.prctl(38, 1, 0, 0, 0) == 0)  # PR_SET_NO_NEW_PRIVS
    paths = landlock(libc, directory, saves)
    # No socket creation, network operations, exec, process launch, debugger,
    # namespace or kernel interfaces. The inherited channel uses read/write.
    allowed = """
        read write readv writev close fstat lseek pread64 pwrite64 fcntl
        brk mmap mprotect madvise mremap munmap mlock munlock mincore
        rt_sigaction rt_sigprocmask rt_sigreturn sigaltstack restart_syscall
        getpid gettid getuid getgid geteuid getegid getppid getrandom
        clock_gettime clock_nanosleep nanosleep gettimeofday time times
        sched_yield sched_getaffinity getrusage sysinfo uname getcwd
        futex set_robust_list rseq exit exit_group
    """.split()
    if paths:
        allowed += """
            openat newfstatat statx getdents64 access faccessat faccessat2
            mkdirat unlinkat renameat renameat2 fsync fdatasync ftruncate
            open stat lstat mkdir unlink rename rmdir
        """.split()
    filt.seccomp_init.argtypes = [UINT]
    filt.seccomp_init.restype = PTR
    filt.seccomp_syscall_resolve_name.argtypes = [STRING]
    filt.seccomp_rule_add_array.argtypes = [PTR, UINT, C.c_int, UINT, PTR]
    filt.seccomp_attr_set.argtypes = [PTR, C.c_int, UINT]
    filt.seccomp_load.argtypes = [PTR]
    filt.seccomp_release.argtypes = [PTR]
    filt.seccomp_release.restype = None
    ctx = filt.seccomp_init(0x00050000 | errno.ENOSYS)  # SCMP_ACT_ERRNO
    require(ctx)
    try:
        require(filt.seccomp_attr_set(ctx, 4, 1) == 0)  # SCMP_FLTATR_CTL_TSYNC
        for name in allowed:
            nr = filt.seccomp_syscall_resolve_name(name.encode('ascii'))
            if nr >= 0:
                require(filt.seccomp_rule_add_array(ctx, 0x7fff0000, nr, 0, None) == 0)
        # CD readers and software renderers can use pthreads. Only allow the
        # glibc/musl thread flags, differing by the obsolete CLONE_DETACHED.
        # No process creation. clone3 returns ENOSYS for libc's fallback.
        # scmp_arg_cmp: argument 0, SCMP_CMP_MASKED_EQ, mask, expected flags.
        thread = C.create_string_buffer(struct.pack('=IIQQ', 0, 7, (1 << 64)-1-0x400000, 0x3d0f00))
        clone = filt.seccomp_syscall_resolve_name(b'clone')
        require(clone >= 0 and filt.seccomp_rule_add_array(ctx, 0x7fff0000, clone, 1, thread) == 0)
        require(filt.seccomp_load(ctx) == 0)
    finally:
        filt.seccomp_release(ctx)
    return paths


def declare(core, name, returns, *args):
    method = getattr(core, 'retro_' + name)
    method.argtypes, method.restype = args, returns
    return method


class Player:
    def __init__(self, core, kind, directory, saves):
        self.core = core
        self.n64 = kind == N64
        self.ports = 4 if self.n64 else 2
        self.system = os.fsencode(saves if self.n64 else directory)
        self.saves = os.fsencode(saves)
        self.options = dict(OPTIONS)
        self.failed = self.shutdown = self.rdp = False
        self.frame = None
        self.format = 0
        self.audio = bytearray()
        self.buttons = (0,) * 4
        self.joy = (0,) * 4
        self.log = LOG(lambda level, fmt: None)
        self.callbacks = []
        for name, prototype, fn in (
                ('environment', ENV, self.environment), ('video_refresh', VIDEO, self.video),
                ('input_poll', POLL, lambda: None), ('input_state', INPUT, self.input),
                ('audio_sample', AUDIO, self.sample), ('audio_sample_batch', BATCH, self.batch)):
            self.callbacks.append((declare(core, 'set_'+name, None, prototype), prototype(self.safe(fn))))
        declare(core, 'api_version', UINT)
        declare(core, 'get_system_info', None, C.POINTER(Info))
        declare(core, 'get_system_av_info', None, C.POINTER(AV))
        declare(core, 'load_game', BOOL, C.POINTER(Game))
        declare(core, 'set_controller_port_device', None, UINT, UINT)
        for op in ('init', 'run', 'unload_game', 'deinit'):
            declare(core, op, None)

    def safe(self, fn):
        # Exceptions cannot be raised through a C callback.
        def invoke(*args):
            try:
                return fn(*args)
            except Exception:
                self.failed = True
                return 0
        return invoke

    def timing(self, info):
        require(1 <= info.fps <= 240 and 8000 <= info.sample_rate <= 192000)
        self.rate = round(info.fps * 1000)
        self.hz = round(info.sample_rate)
        self.base = info.width, info.height

    def environment(self, command, data):
        cmd = command & ~0x10000  # RETRO_ENVIRONMENT_EXPERIMENTAL
        if cmd == 7:
            self.shutdown = True
            return True
        if cmd == 14:  # SET_HW_RENDER. No OpenGL/Vulkan context is supplied.
            self.failed = True
            return False
        if cmd == 51:
            return True  # GET_INPUT_BITMASKS
        if not data:
            return False
        if cmd in (9, 30, 31):
            STRING.from_address(data).value = self.saves if cmd == 31 else self.system
        elif cmd == 10:
            value = UINT.from_address(data).value
            if value not in FORMATS:
                self.failed = True
                return False
            self.format = value
        elif cmd == 15:
            var = Variable.from_address(data)
            value = self.options.get(var.key)
            var.value = value
            if var.key == b'mupen64plus-rdp-plugin':
                self.rdp = True
            return value is not None
        elif cmd == 16:
            # GET_CORE_OPTIONS_VERSION is unsupported. Cores may advertise
            # their default choices through the v0 SET_VARIABLES interface.
            for index in range(512):
                var = Variable.from_address(data + C.sizeof(Variable) * index)
                if not var.key:
                    break
                default = (var.value or b'').partition(b';')[2].strip().split(b'|', 1)[0]
                if default:
                    self.options.setdefault(var.key, default)
        elif cmd == 27:
            PTR.from_address(data).value = C.cast(self.log, PTR).value
        elif cmd == 32:
            self.timing(AV.from_address(data))
        elif cmd in (3, 17, 49):
            BOOL.from_address(data).value = cmd == 3
        elif cmd == 24:
            C.c_uint64.from_address(data).value = (1 << 1) | (1 << 5)
        elif cmd in (39, 47, 61):
            UINT.from_address(data).value = {39: 0, 47: 3, 61: self.ports}[cmd]
        else:
            return cmd in (11, 35, 37)
        return True

    def sample(self, left, right):
        if len(self.audio) < AUDIO_MAX * 4:
            self.audio.extend(SAMPLE.pack(left, right))

    def batch(self, data, count):
        n = min(count, AUDIO_MAX - len(self.audio)//4)
        if n:
            require(data)
            self.audio.extend(C.string_at(data, n * 4))
        return count  # Consume excess instead of making the core retry.

    def input(self, port, device, index, button):
        if port >= self.ports:
            return 0
        if device == 1 and not index:
            if button == 256:
                return self.joy[port]
            return int(button < len(BITS) and self.joy[port] & (1 << button) != 0)
        if self.n64 and device == 5 and index == 0 and button in (0, 1):
            flags = self.buttons[port]
            minus, plus = (6, 7) if button == 0 else (4, 5)
            return 32767 * (((flags >> plus) & 1) - ((flags >> minus) & 1))
        return 0

    def video(self, data, width, height, pitch):
        if not data:
            return  # Duplicate the last completed frame.
        require(data != PTR(-1).value and 0 < width <= 1024 and 0 < height <= 768)
        row = width * FORMATS[self.format]
        require(row <= pitch <= 65536)
        pixels = C.string_at(data, row * height) if pitch == row else b''.join(
            C.string_at(data + i * pitch, row) for i in range(height))
        self.frame = width, height, self.format, pixels

    def step(self, pads):
        self.buttons = pads
        self.joy = tuple(sum(((mask >> bit) & 1) << index for index, bit in enumerate(BITS))
                         for mask in pads)
        self.audio.clear()
        self.core.retro_run()
        require(not self.failed)
        if self.shutdown:
            return
        if self.frame is None:
            width, height = self.base
            require(0 < width <= 1024 and 0 < height <= 768)
            self.frame = width, height, self.format, bytes(width * height * FORMATS[self.format])
        width, height, fmt, pixels = self.frame
        return FRAME.pack(width, height, fmt, self.rate, self.hz, len(self.audio)//4), pixels, self.audio


def write_all(fd, packet):
    for part in packet:
        view = memoryview(part)
        while view:
            written = os.write(fd, view)
            require(written > 0)
            view = view[written:]


def serve(fd, player, path, source, size, paths):
    core = player.core
    require(core.retro_api_version() == 1)
    for setter, callback in player.callbacks:
        setter(callback)
    info = Info()
    core.retro_get_system_info(C.byref(info))
    game = Game(path=os.fsencode(path))
    if info.fullpath:
        require(paths)
    else:
        require(0 < size <= MAX_ROM_DATA)
        rom = bytearray(size)
        require(source.readinto(rom) == size)
        game.data = C.addressof(C.c_char.from_buffer(rom))
        game.size = size
    source.close()
    core.retro_init()
    try:
        require(not player.failed and core.retro_load_game(C.byref(game)))
        try:
            require(not player.failed and not player.shutdown and (not player.n64 or player.rdp))
            for port in range(player.ports):
                core.retro_set_controller_port_device(port, 1)
            info = AV()
            core.retro_get_system_av_info(C.byref(info))
            player.timing(info)
            require(not player.failed and not player.shutdown)
            write_all(fd, (b'ZS01',))
            while True:
                data = os.read(fd, PADS.size)
                if not data:
                    return
                while len(data) < PADS.size:
                    rest = os.read(fd, PADS.size - len(data))
                    require(rest)
                    data += rest
                frame = player.step(PADS.unpack(data))
                if not frame:
                    return
                write_all(fd, frame)
        finally:
            core.retro_unload_game()
    finally:
        core.retro_deinit()


def main(core_path, game, descriptor):
    require(os.getuid() != 0 and os.getuid() == os.geteuid() and sys.byteorder == 'little')
    require(sys.platform == 'linux' and os.uname().machine in ('x86_64', 'aarch64'))
    kind, ext = os.path.basename(core_path).split('_libretro.')
    require(os.path.isabs(core_path) and kind in CORES and ext == 'so')
    fd = int(descriptor)
    require(fd >= 3)
    channel = socket.socket(fileno=fd)
    require(channel.family == socket.AF_UNIX and channel.type == socket.SOCK_STREAM)
    channel.getpeername()
    channel.setblocking(True)
    channel.detach()
    if fd != 3:
        os.dup2(fd, 3, inheritable=False)
    os.closerange(4, max(os.sysconf('SC_OPEN_MAX'), fd+1))
    limits()
    os.umask(0o077)
    directory = os.getcwd()
    folder = os.stat(directory)
    require(folder.st_uid == os.getuid() and not folder.st_mode & 0o077)
    require(os.path.dirname(game) == directory and stat.S_ISREG(os.lstat(game).st_mode))
    saves = os.path.join(directory, 'saves')
    os.mkdir(saves, mode=0o700)
    # No library resolution relative to the staging directory.
    os.chdir('/')
    os.environ.clear()
    os.environ.update(HOME=saves, TMPDIR=saves, LANG='C', OMP_NUM_THREADS='1')
    core = C.CDLL(core_path, mode=os.RTLD_LOCAL | os.RTLD_NOW)
    player = Player(core, kind, directory, saves)
    with open(game, 'rb', buffering=0) as source:
        size = os.fstat(source.fileno()).st_size
        paths = restrict(directory, saves)
        serve(3, player, game, source, size, paths)


if __name__ == '__main__':
    try:
        main(*sys.argv[1:])
    except (AttributeError, OSError, TypeError, ValueError, OverflowError, MemoryError):
        sys.exit(1)
