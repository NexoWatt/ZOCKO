"""Compile a synthetic libretro ABI fixture. No BIOS, game or network required."""
import base64
from contextlib import ExitStack, contextmanager
import ctypes as C
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import unittest

import premium_core
import premium_retro_worker as worker

STUB = r"""
#include <stdint.h>
#include <stdio.h>
#include <stdbool.h>
#include <stdlib.h>
#include <pthread.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>
struct info { const char *name, *version, *ext; bool path, block; };
struct game { const char *path; void *data; size_t size; const char *meta; };
struct av { unsigned w,h,mw,mh; float aspect; double fps, rate; };
struct option { const char *key,*value; };
static bool (*env)(unsigned,void *);
static void (*video)(const void *,unsigned,unsigned,size_t);
static void (*sample)(int16_t,int16_t);
static size_t (*batch)(const int16_t *,size_t);
static void (*poll)(void);
static int16_t (*input)(unsigned,unsigned,unsigned,unsigned);
static unsigned ports, step;
static int scenario;
unsigned retro_api_version(void) { return 1; }
void retro_set_environment(bool (*f)(unsigned,void *)) { env=f; }
void retro_set_video_refresh(void (*f)(const void *,unsigned,unsigned,size_t)) { video=f; }
void retro_set_audio_sample(void (*f)(int16_t,int16_t)) { sample=f; }
void retro_set_audio_sample_batch(size_t (*f)(const int16_t *,size_t)) { batch=f; }
void retro_set_input_poll(void (*f)(void)) { poll=f; }
void retro_set_input_state(int16_t (*f)(unsigned,unsigned,unsigned,unsigned)) { input=f; }
void retro_get_system_info(struct info *i) { i->path=FULL; }
void retro_get_system_av_info(struct av *av) { *av=(struct av){4,2,4,2,2,59.94,44100}; }
void retro_set_controller_port_device(unsigned i,unsigned d){ if(d==1)ports|=1<<i; }
void retro_init(void){}
void retro_deinit(void){}
void retro_unload_game(void){}
static void *check_thread(void *arg) {
    if(socket(AF_INET,SOCK_STREAM,0)>=0 || fopen("/etc/os-release","r"))return NULL;
    return arg;
}
bool retro_load_game(const struct game *g){
    if (!g || !g->path || socket(AF_INET,SOCK_STREAM,0)>=0 || fopen("/etc/os-release","r")) return false;
    pthread_t thread;
    void *result;
    if(pthread_create(&thread,NULL,check_thread,&step)||pthread_join(thread,&result)||result!=&step)return false;
    const char *save=NULL;
    if (!env(31,&save)||!save||!strstr(save,"/saves")) return false;
    if (FULL) {
        if (g->data||g->size) return false;
        FILE *f=fopen(g->path,"rb");
        if (!f||fgetc(f)!='0'||fopen(g->path,"wb")) return false;
        fclose(f);
        char dest[1024];snprintf(dest,sizeof dest,"%s/test.srm",save);
        f=fopen(dest,"wb");if(!f)return false;fputc(42,f);fclose(f);
        scenario='0';
    } else {
        if (!g->data||g->size!=1) return false;
        scenario=*(char *)g->data;
    }
    struct option choice={"mupen64plus-rdp-plugin",NULL};
    if (!env(15,&choice)||!choice.value||strcmp(choice.value,"angrylion")) return false;
    bool dupe=false;
    if(!env(3,&dupe)||!dupe||!env(65536+51,NULL))return false;
    unsigned fmt=scenario=='F'?4:2;
    env(10,&fmt);
    if(scenario=='G')env(14,NULL);
    return scenario!='R';
}
void retro_run(void){
    poll();
    if(scenario=='S'){env(7,NULL);return;}
    if(scenario=='H'){video((void *)-1,4,2,8);return;}
    if(scenario=='P'){video(&step,4,2,7);return;}
    if(scenario=='W'){video(&step,1100,2,2200);return;}
    if(step==0||step==2)video(NULL,4,2,0);
    else if(step==1){
        uint16_t p[2][6]={{ports,input(0,1,0,8),input(1,1,0,0),input(2,1,0,9),65535,65535},
                           {input(3,1,0,256),input(0,5,0,0),input(0,5,0,1),input(4,1,0,0),65535,65535}};
        video(p,4,2,sizeof p[0]);
        sample(-10,30);
        static int16_t samples[10000]={200,-201};
        if(batch(samples,5000)!=5000)env(7,NULL);
    } else {
        unsigned fmt=step==3?1:0;env(10,&fmt);
        uint32_t p[4]={1,2,3,4};
        video(p,2,2,fmt==1?8:4);
        struct av av={2,2,2,2,1,50,48000};env(32,&av);
    }
    step++;
}
"""


@unittest.skipUnless(sys.platform == 'linux' and os.getuid() and shutil.which('cc'),
                     'Unprivileged Linux with a C compiler required')
class WorkerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        for full in (0,1):
            subprocess.run(['cc','-pthread','-shared','-fPIC','-O1','-x','c','-',f'-DFULL={full}',
                            '-o',str(cls.root/f'core{full}.so')], input=STUB, text=True, check=True)

    @contextmanager
    def run_game(self, mode=b'0', name='mupen64plus_next', full=False):
        with tempfile.TemporaryDirectory(dir=self.root) as tmp:
            directory = Path(tmp)
            stage = directory/'stage'
            stage.mkdir(mode=0o700)
            game = stage/'game.z64'
            game.write_bytes(mode)
            core = directory/(name+'_libretro.so')
            os.link(self.root/f'core{int(full)}.so', core)
            client, peer = socket.socketpair()
            client.settimeout(4)
            with client, peer, subprocess.Popen([sys.executable,'-I','-B',worker.__file__,core,
                    game,str(peer.fileno())],cwd=stage,env={},pass_fds=(peer.fileno(),),
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL) as proc:
                peer.close()
                try:
                    yield client,proc,stage
                finally:
                    client.close()
                    try:
                        proc.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        raise

    def frame(self, channel):
        mask = struct.pack('<4H', 1+16+128,2,256,512+4096+8192)
        channel.sendall(mask[:3])
        channel.sendall(mask[3:])
        head = worker.FRAME.unpack(channel.recv(worker.FRAME.size, socket.MSG_WAITALL))
        width, height, fmt, _, _, count = head
        image = channel.recv(width*height*worker.FORMATS[fmt],socket.MSG_WAITALL)
        audio = channel.recv(4*count,socket.MSG_WAITALL) if count else b''
        return head,image,audio

    def test_video_audio_and_inputs(self):
        for kind in sorted(worker.CORES):
            with self.subTest(core=kind), self.run_game(name=kind) as (conn,proc,_):
                self.assertEqual(conn.recv(4,socket.MSG_WAITALL),b'ZS01')
                self.assertEqual(self.frame(conn),((4,2,2,59940,44100,0),bytes(16),b''))
                head,image,audio = self.frame(conn)
                self.assertEqual(head,(4,2,2,59940,44100,4096))
                self.assertEqual(len(audio),16384)
                self.assertEqual(audio[:8],struct.pack('<4h',-10,30,200,-201))
                n64 = kind == worker.N64
                self.assertEqual(struct.unpack('<8H',image),(15 if n64 else 3,1,1,int(n64),12290 if n64 else 0,
                    32767 if n64 else 0,32769 if n64 else 0,0))
                self.assertEqual(self.frame(conn)[1:],(image,b''))
                self.assertEqual(self.frame(conn)[:2],((2,2,1,50000,48000,0),struct.pack('<4I',1,2,3,4)))
                self.assertEqual(self.frame(conn)[0],(2,2,0,50000,48000,0))
                conn.close()
                self.assertEqual(proc.wait(timeout=2),0)

    def test_launcher_to_worker(self):
        with ExitStack() as stack:
            stage = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=self.root)))
            core = self.root / 'mupen64plus_next_libretro.so'
            os.link(self.root / 'core0.so', core)
            game = stage / 'game.z64'
            game.write_bytes(b'0')
            game.chmod(0o400)
            instance = premium_core.Runner(stack, core, game, 'n64')
            output = instance.frame([1, 2, 256, 512], 2)
            self.assertEqual(struct.unpack('<8H', base64.b64decode(output['pixels'])),
                             (15, 1, 1, 1, 2, 0, 0, 0))
            self.assertEqual(len(base64.b64decode(output['audio'])), 16384)
        self.assertFalse(stage.exists())

    def test_file_backed_core_needs_landlock(self):
        abi = C.CDLL(None).syscall(444,None,0,1)
        with self.run_game(full=True) as (conn,proc,stage):
            header=conn.recv(4,socket.MSG_WAITALL)
            if abi>=3:
                self.assertEqual(header,b'ZS01')
                self.assertEqual((stage/'saves/test.srm').read_bytes(),b'*')
            else:
                self.assertEqual(header,b'')
                self.assertEqual(proc.wait(timeout=2),1)

    def test_invalid_load_and_frame_errors(self):
        for mode in b'FGHRPWS':
            with self.subTest(mode=chr(mode)), self.run_game(bytes([mode])) as (conn,proc,_):
                if mode not in b'FGR':
                    self.assertEqual(conn.recv(4,socket.MSG_WAITALL),b'ZS01')
                    conn.sendall(bytes(8))
                self.assertEqual(conn.recv(1),b'')
                self.assertEqual(proc.wait(timeout=2),0 if mode==ord('S') else 1)


if __name__ == '__main__':
    unittest.main()
