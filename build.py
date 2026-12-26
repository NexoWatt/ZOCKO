"""Bundle ZOCKO for Android, the standalone demo and Linux. Only Python 3.9+ required."""
import base64, os
from pathlib import Path
from design.art import poster
os.chdir(Path(__file__).parent)
def read(file):
    return Path(file).read_text(encoding="utf-8").strip()
def fonts():
    for path in sorted(Path('fonts').glob('*.woff2')):
        family = 'Race' if 'racing' in path.name else 'Space'
        weight = path.name.split('-')[-2]
        data = base64.b64encode(path.read_bytes()).decode('ascii')
        yield f'@font-face{{font-family:{family};font-weight:{weight};src:url(data:font/woff2;base64,{data}) format("woff2")}}'
html = read('design/layout.html')
for token,value in {'FONTS':''.join(fonts()),'MARK':read('design/mark.svg'),'TYPE':read('design/type.svg'),'ART':poster(),'STYLES':read('design/theme.css'),'LOGIC':read('main.js'),'GAME':read('game.js'),'OFL':''.join(read(f)+'\n' for f in sorted(Path('third-party').glob('*.txt')))}.items():
    assert '{{'+token+'}}' in html
    html = html.replace('{{'+token+'}}',value)
for dst in ['web','android/assets']:
    Path(dst).mkdir(exist_ok=True,parents=True)
    Path(dst,'index.html').write_text(html,encoding="utf-8")
