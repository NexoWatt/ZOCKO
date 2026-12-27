"""Install battery and hardware volume controls in the PC image only."""
from pathlib import Path
import shutil
import sys
import xml.etree.ElementTree as ET

base = Path(sys.argv[1])
console = base / "linux/console"
config = console / "openbox.xml"
page = base / "web/index.html"
shutil.copyfile(Path(__file__).with_name("volume.py"), console / "volume.py")
bindings = []
for key, action in [("RaiseVolume", "up"), ("LowerVolume", "down"), ("Mute", "mute")]:
    command = "/usr/bin/python3 -I -B /usr/share/zocko/linux/console/volume.py " + action
    bindings.append(f'<keybind key="XF86Audio{key}"><action name="Execute"><command>{command}</command></action></keybind>')
xml = config.read_text()
if xml.count("</keyboard>") != 1:
    raise ValueError("Keine eindeutige Tastaturbelegung")
xml = xml.replace("</keyboard>", "\n".join(bindings) + "\n</keyboard>")
ET.fromstring(xml)
config.write_text(xml)
old = "function clock(){\n  let info={online:navigator.onLine,battery:-1};"
replacement = """let deckCharge=-1;
async function readBattery(){
 try{
   const result=await hostAPI('deck',{action:'battery'});
   if(result?.ok&&Number.isInteger(result.charge)){
     deckCharge=result.charge;clock();
   }
 }catch{}
}
setTimeout(readBattery,1700);setInterval(readBattery,30000);
function clock(){
  let info={online:navigator.onLine,battery:deckCharge};"""
text = page.read_text()
if text.count(old) != 1:
    raise ValueError("Unbekannte Akkuanzeige")
page.write_text(text.replace(old,replacement))
