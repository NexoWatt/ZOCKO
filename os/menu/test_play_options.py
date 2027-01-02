"""Per-launch controls, safe fallback and mocked kiosk on PC and Raspberry Pi."""
from pathlib import Path
from types import SimpleNamespace
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "os/bin"))
import browser_bar
import game_graphics as graphics
import game_sessions
import zge_live

TITLE = "zlocal:native:zg-kardyron"
KIPU = "zlocal:native:kipu"


class Play(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(graphics, "PLAY", self.home / "profiles"))
        self.enterContext(patch.object(zge_live, "LIVE", self.home / "live"))

    def settings(self, game=TITLE, **change):
        with patch.object(os, "getuid", return_value=1000), patch.object(os, "geteuid", return_value=1000):
            return graphics.request(dict(action="graphics-play", id=game, **change))

    def test_isolated_settings_and_rejected_options(self):
        self.assertTrue(self.settings(scope="cpu")["ok"])
        self.assertEqual(self.settings(limit=60)["scope"], "cpu")
        self.assertTrue(self.settings(meter=True)["meter"])
        self.assertIsNone(self.settings(KIPU)["meter"])
        self.assertEqual(self.settings(KIPU)["scope"], "system")
        for bad in (dict(limit=True), dict(scope="overclock"), dict(scope="cpu", meter=True),
                    dict(path="/tmp"), dict(meter=1), dict(limit=-1), dict(scope=None)):
            self.assertFalse(self.settings(**bad)["ok"])
        for game in ("steam:1", "native:unknown", "../../x", "screen:xbox", []):
            self.assertFalse(self.settings(game)["ok"])
        self.assertFalse(self.settings(KIPU, limit=30)["ok"])
        self.assertEqual(self.settings()["limit"], 60)
        graphics.PLAY.unlink()
        graphics.PLAY.symlink_to(self.home / "unrelated")
        self.assertFalse(self.settings(scope="cpu")["ok"])

    def test_verified_game_options_only(self):
        self.settings(scope="off")
        self.settings(meter=True)
        args = ["KARDYRON", "--rendering-method", "gl_compatibility", "--", "--pi"]
        env = dict(ZOCKO_GAME_ID="kardyron", DISPLAY=":0")
        with patch.object(os, "getuid", return_value=1000), patch.object(os, "geteuid", return_value=1000):
            self.assertEqual(graphics.play_options(args, env, None, False), (args, env))
            actual, updated = graphics.play_options(args, env, None, True)
            self.assertEqual(actual, args[:3]+["--max-fps", "30"]+args[3:])
            self.assertIn("fps", updated["GALLIUM_HUD"])
            self.assertNotIn("GALLIUM_HUD", env)
            self.settings(limit=60)
            self.settings(meter=False)
            again, clean = graphics.play_options(args, updated, None, True)
            self.assertEqual(again[4], "60")
            self.assertEqual(clean, env)
            self.assertEqual(graphics.play_options(again, env, None, True)[0], again)

    def test_only_the_same_launch_can_restrict_a_lease(self):
        self.settings(scope="cpu")
        with subprocess.Popen([sys.executable, "-c", "import time;time.sleep(10)"],
                              start_new_session=True) as game:
            try:
                fields = Path(f"/proc/{game.pid}/stat").read_bytes().rsplit(b") ", 1)[1].split()
                start = int(fields[19])
                def scope():
                    return browser_bar.game_scope(game.pid, self.home)
                graphics.restrict_boost(game_sessions.Identity("local", TITLE, game.pid, start-1), self.home)
                self.assertEqual(scope(), "system")
                launch = game_sessions.Identity("local", TITLE, game.pid, start)
                graphics.restrict_boost(launch, self.home)
                self.assertEqual(scope(), "cpu")
                self.settings(scope="off")
                graphics.restrict_boost(launch, self.home)
                self.assertEqual(scope(), "off")
                pairing = browser_bar.PairWindows()
                output = f'WM_CLASS = "game", "KARDYRON"\n_NET_WM_PID = {game.pid}\n'.encode()
                with patch.object(subprocess, "run", return_value=SimpleNamespace(stdout=output, returncode=0)):
                    self.assertEqual(browser_bar.external_window(41, pairing), "Game")
                    self.assertEqual(pairing.game_pid, game.pid)
            finally:
                game.terminate()
        self.assertEqual(browser_bar.game_scope(0, self.home), "system")

    def test_live_requires_current_session_and_fresh_sample(self):
        token = "b"*32
        owner = game_sessions.Identity("local", TITLE, 432, 812)
        data = dict(action="graphics-live", id=token)
        with patch.object(os, "uname", return_value=SimpleNamespace(machine="aarch64")), \
             patch.object(game_sessions, "_tokens", {owner:token}), \
             patch.object(game_sessions, "_process", return_value=(432, 812)), \
             patch.object(graphics.hardware, "_temperature", return_value=63), \
             patch.object(graphics.hardware, "_memory", return_value=(8192, 4021)):
            for age, start, expected in ((0, 812, 46), (0, 811, None), (6, 812, None)):
                zge_live.LIVE.write_text(json.dumps(dict(state="active", pid=432, start=start,
                    updated=time.monotonic()-age, fps=46)))
                self.assertEqual(graphics._live(data), dict(ok=True, cpu=63, available=4021, fps=expected))
            self.assertFalse(graphics._live(dict(data, pid=432))["ok"])

    def test_automatic_pressure_preserves_manual_choice(self):
        for arch, gpu in (("x86_64", "Intel HD Graphics 500"), ("aarch64", "V3D 7.1")):
            hardware = dict(ok=True, arch=arch, ramTotal=8192, ramAvailable=700, cores=4,
                            accelerated=True, renderer=gpu, cpuTemp=71)
            screen = "HDMI-1 connected primary 1920x1080+0+0\n   1920x1080  50.00*+"
            with patch.object(graphics.hardware, "request", return_value=hardware), \
                 patch.object(graphics.hardware, "_probe", return_value=screen), \
                 patch("premium_graphics.apply"):
                profile = graphics._profile("native:pingus", "", "auto")
                self.assertEqual((profile["width"], profile["height"], profile["fps"]), (960, 540, 25))
                manual = graphics._profile("native:pingus", "", "quality")
                self.assertEqual((manual["width"], manual["fps"]), (1920, 50))

    def test_kiosk_and_dynamic_resolution(self):
        subprocess.run(["node", "-e", KIOSK], cwd=ROOT, timeout=15, check=True)


KIOSK = r"""
const assert=require('node:assert/strict'), vm=require('node:vm');
const read=f=>require('node:fs').readFileSync(f,'utf8');
const id='c'.repeat(32), game='zlocal:native:zg-kardyron';
async function test(arch){
 const modal={hidden:true}, calls=[], fields={};
 const api={
   __ZOCKO_GAME_COVERS__:{},window:{addEventListener(){}},modal,osRollbackPending:false,
   performance:{now:()=>0},
   document:{querySelector(){return null},addEventListener(){}},stage:{querySelector(){return null}},
   setTimeout(){},clearTimeout(){},osMenuPoll(f){api.poll=f},
   hub:{profile:()=>({arch,ramMiB:8000,refresh:50})},
   get:id=>({id,name:'Spiel'}),osStreams:{liveTitle(){}},system(){},
   dialog(title,note,options){
     api.options=options.map(x=>x[0]);
     modal.hidden=false;
     modal.firstChild={classList:{add(){}},dataset:{},querySelector(id){return fields[id]??={}}};
   },
   async hostAPI(_,request){
     calls.push({...request});
     if(request.action==='sessions')return {ok:true,sessions:[{id,kind:'local',game}]};
     if(request.action==='graphics-play')return {ok:true,scope:'system',limit:0,meter:null,canLimit:true,canMeter:true};
     if(request.action==='graphics-live')return {ok:true,cpu:67,available:4510,fps:49};
     return {ok:true,volume:request.volume??95,muted:request.muted??false};
   }
 };
 const run=script=>vm.runInNewContext(script,api);
 run(read('os/menu/gaming.js')+'\n'+read('os/menu/game_sessions.js')+'\nthis.sessions=osSessions');
 await api.sessions.action('show');
 assert(api.options.includes('session:quick:'+id));
 await api.sessions.action('quick:'+id);
 await api.poll();
 assert.equal(fields['#quick-cpu'].textContent,'67 °C');
 assert.equal(fields['#quick-fps'].textContent,'49 FPS');
 await api.sessions.action('louder:'+id);
 assert.equal(calls.at(-1).volume,100);
 await api.sessions.action('mute:'+id);
 assert.equal(calls.at(-1).muted,true);
 assert(api.options.includes('games:boost:'+game));
 await api.window.zockoGames.action('boost:'+game);
 assert.equal(api.options.includes('games:tune:cpu:'+game),arch==='arm64');
 await api.window.zockoGames.action('tune:cap30:'+game);
 assert.deepEqual(calls.at(-1),{action:'graphics-play',id:game,limit:30});
 run(read('design/quality.js'));
 const quality=api.window.ZQuality({hub:api.hub,host:()=>'linux',read:()=>({})});
 quality.begin('jet');quality.record(41,32);
 assert.equal(quality.settings().limit,50);
 assert.equal(quality.lastSample('jet').fps,41);
 assert.equal(quality.lastSample('other'),null);
 const controller=run(read('game.js').replace('window.jetStart =','this.adapt=autoScale;window.jetStart =')+'\nthis.adapt()');
 assert.equal(controller.observe(31,35,60),false);
 assert.equal(controller.observe(31,35,60),true);
 assert.equal(controller.ratio,.85);
 for(let i=0;i<5;i++)assert.equal(controller.observe(60,17,60),false);
 assert.equal(controller.observe(60,17,60),true);
 assert.equal(controller.ratio,1);
 // Run the real loop with synthetic 35 ms frames. Keep the 1080p CSS box intact.
 const ctx=new Proxy({},{get:()=>()=>({addColorStop(){}})});
 let t=0,next,canvas;
 api.document.createElement=()=>({style:{},dataset:{},setAttribute(){},addEventListener(){},remove(){},focus(){},
   getContext:()=>ctx,getBoundingClientRect:()=>({width:1920,height:1080})});
 api.document.body={appendChild:c=>{canvas=c}};
 api.document.removeEventListener=api.window.removeEventListener=api.cancelAnimationFrame=()=>{};
 api.devicePixelRatio=1;
 api.performance={now:()=>t};
 api.requestAnimationFrame=f=>{next=f;return 1};
 for(const explicit of [false,true]){
   api.window.ZockoQuality=api.window.ZQuality({hub:api.hub,host:()=>'linux',
     read:()=>explicit?{mode:'balanced'}:{}});
   api.window.ZockoQuality.begin('jet');
   api.window.jetStart(()=>{});
   api.window.jetInput('a');
   assert.equal(canvas.width,1600);
   for(let i=0;i<60;i++){t+=35;next(t)}
   assert.equal(canvas.width,explicit?1600:1360);
   assert.equal(canvas.getBoundingClientRect().width,1920);
   api.window.jetStop();
 }
}
Promise.all(['arm64','x86_64'].map(test)).catch(e=>{console.error(e);process.exitCode=1});
"""

if __name__ == "__main__":
    unittest.main()
