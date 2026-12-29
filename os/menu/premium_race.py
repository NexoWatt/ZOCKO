"""Use the integrated Kurvenwind simulation clock in the OS kiosk only."""


def install(text, change):
    # The per-launch options live on a temporary copy of the game item.
    # Library previews and ordinary starts never read or write race records.
    text = change(text, "if(id==='kurvenwind')return window.ZKurvenwind.create(canvas);",
                  """if(id==='kurvenwind')return window.ZKurvenwind.create(canvas,
     item.rally&&canvas.closest('#console')?window.zockoRace?.(item.rally):null);""")
    start = text.index("/* Kurvenwind ·")
    end = text.index("window.ZKurvenwind={create};", start) + len("window.ZKurvenwind={create};")
    before, text, after = text[:start], text[start:end], text[end:]
    text = change(text, "window.ZKurvenwind={create};",
                  """window.ZKurvenwind={create,courses:tracks.map(t=>({
   name:t.name,length:t.span*(t.bend.length-1)+150
 }))};""")
    text = change(text, "function create(canvas){", "function create(canvas,rally){")
    text = change(text, "track=tracks[index=i];",
                  "track=tracks[index=i];rally?.reset();")
    text = change(text, "start((index+1)%tracks.length);",
                  "start(rally?index:(index+1)%tracks.length);")
    # Use simulation steps, including those without a paint on slow devices.
    text = change(text, "     }\n   }\n   function tree(x,y,q){",
                  """     }
     if(canvas.isConnected)rally?.step(ticks,h.x,h.d,state==='finish');
   }
   function tree(x,y,q){""")
    text = change(text, "text(index===2?'GESAMT '",
                  "text(rally?'START  STRECKE WIEDERHOLEN':index===2?'GESAMT '")
    text = change(text, "text(index===2?'A  NEUE RALLYE'",
                  "text(rally?'A  NOCH EINMAL':index===2?'A  NEUE RALLYE'")
    text = change(text, "text('START  STRECKE WIEDERHOLEN',192,164,paper,1,true);",
                  """if(rally)text(rally.result(),192,164,paper,1,true);
       else text('START  STRECKE WIEDERHOLEN',192,164,paper,1,true);""")
    text = change(text, "function draw(){course();vehicle();hud()}\n   start(0);draw();",
                  """function draw(){
     course();
     rally?.paint(ctx,rect,car.d,CY,ticks);
     vehicle();hud();
     if(rally){
       panel(82,29,220,15);
       text(rally.status(ticks,state),192,33,cyan,1,true);
     }
   }
   start(rally?.index??0);draw();""")
    return before + text + after
