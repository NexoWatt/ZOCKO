"""Inject per-game controls into the staged kiosk without editing shared sources."""


def install(text, change):
    # A running game owns a snapshot. Paused and parked games, all menus and
    # the remapping wizard must always use the device's ordinary bindings.
    text = change(text, "const controls=Array.from(panel.querySelectorAll('button'));",
                  """const padProfile=window.zockoPadProfile?.(item);
   const controls=Array.from(panel.querySelectorAll('button'));""")
    text = change(text, "     key(k,down){\n       if(!down)return input(k,false);",
                  """     get padProfile(){return running&&!paused&&!keypad&&padProfile?.enabled()?padProfile:null},
     key(k,down){
       if(!down)return input(k,false);""")
    # Keep ZPad's normal release handling. It remembers the mapped key per
    # press, even if a game is paused or the device disconnects while held.
    text = change(text, "const key=map.get(raw);",
                  """const logical=map.get(raw);
     const key=(!wizard&&window.Retro?.active?.padProfile?.buttons[logical])||logical;""")
    # The existing calibration function supplies both the analogue readout
    # (Kurvenwind) and the left stick's digital edge detection (e.g. NES).
    text = change(text, "const v={...d.axes};",
                  """const tune=window.Retro?.active?.padProfile?.tune;
     const v=tune?calibrated(d.raw,tune):{...d.axes};""")
    text = change(text, "function readPad(d,pad){",
                  """const axisValue=v=>Number.isFinite(v)?Math.min(1,Math.max(-1,v)):0;
   function readPad(d,pad){""")
    text = change(text, "const buttons=pad.buttons||[],axes=pad.axes||[];",
                  """const buttons=pad.buttons||[],axes=pad.axes||[];
     const tune=window.Retro?.active?.padProfile?.tune;
     const tuned=tune?calibrated([axisValue(axes[0]),axisValue(axes[1]),0,0,0,0],tune):null;""")
    text = change(text, "if(Math.abs(amount)>(d.held.has(raw)?.36:.60))keys.add(raw);",
                  """const level=tuned&&i<2&&d.map.get(raw)===stick.get(raw)?(i?tuned.ly:tuned.lx):amount;
       if(Math.abs(level)>(d.held.has(raw)?.36:.60))keys.add(raw);""")
    # Preview the same curve using the controller's last sample. No new
    # polling loop or dependency on the OS player number is introduced.
    text = change(text, "window.ZPad.read=read;", """window.ZPad.read=read;
   window.ZPad.previewStick=tune=>{
     const d=current();
     if(!d||asleep)return null;
     const {lx,ly}=calibrated(d.raw,tune||d.tune);
     return {lx,ly,defaults:{...d.tune}};
   };""")
    text = change(text, "if(window.ZPad.read===read)delete window.ZPad.read;",
                  "if(window.ZPad.read===read){delete window.ZPad.read;delete window.ZPad.previewStick}")
    return text
