"""Read-only Pi checker on an offline file URL, including folder selection."""
import os
from pathlib import Path
import tempfile
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / 'docs/pi-check.html').as_uri()
DTB = 'bcm2712-rpi-5-b.dtb'
MOCK = """() => {
  const dt=new Uint8Array(2048), view=new DataView(dt.buffer);
  for(const [i,n] of [0xd00dfeed,2048,56,1800,40,17,16,0,248,1744].entries())view.setUint32(4*i,n);
  dt.set(new TextEncoder().encode('raspberrypi,5-model-b vc4-kms-v3d-pi5'),76);
  const template={
    'bcm2712-rpi-5-b.dtb':dt,'bcm2712-d-rpi-5-b.dtb':dt,'bcm2712d0-rpi-5-b.dtb':dt,
    'overlays/README':'ZOCKO', 'overlays/overlay_map.dtb':dt,'overlays/vc4-kms-v3d.dtbo':dt,
    'overlays/vc4-kms-v3d-pi5.dtbo':dt, 'initramfs':new Uint8Array([31,139,8,...new Uint8Array(4096)])
  };
  const k=new Uint8Array(1048576);
  k.set(new TextEncoder().encode('ARMd'),56);
  template['kernel_2712.img']=k;
  const config=s=>('# ZOCKO OS\\n[all]\\nos_prefix='+s+'/\\nkernel=kernel_2712.img\\n#').padEnd(511)+'\\n';
  window.store={'config.txt':config('A'),'tryboot.txt':config('B')};
  window.seen=[];
  for(const slot of ['A','B']){
    for(const [name,value] of Object.entries(template))store[slot+'/'+name]=value;
    store[slot+'/cmdline.txt']='quiet zocko.slot='+slot+'\\n';
  }
  const dir=(name,path)=>({name,
    async getDirectoryHandle(key,...args){
      if(args.length||window.absent===key)throw new DOMException('missing','NotFoundError');
      return dir(key,path+key+'/');
    },
    async getFileHandle(key,...args){
      const target=path+key;
      seen.push(target);
      if(args.length||!(target in store))throw new DOMException('missing','NotFoundError');
      return {getFile:async()=>new File([store[target]],key)};
    }
  });
  window.showDirectoryPicker=async args=>{
    if(args.mode!=='read')throw Error();
    return dir('ZOCKO','');
  }
}"""

with sync_playwright() as pw:
    chrome=os.getenv('ZOCKO_CHROMIUM')
    b=pw.chromium.launch(**({'executable_path':chrome} if chrome else {}))
    p=b.new_page(offline=True)
    p.set_default_timeout(4500)
    errors=[]
    p.on('request',lambda r: errors.append('network') if r.url.startswith('http') else None)
    p.on('pageerror',lambda e: errors.append(str(e)))
    p.add_init_script('('+MOCK+')()')
    p.goto(PAGE)

    def check_root():
        p.locator('#card').click()
        p.locator('#report').wait_for()
        return p.locator('#slots .bad').all_text_contents()

    assert check_root()==[]
    assert 'Normalstart (config.txt) → A' in p.inner_text('#route')
    assert 'Teststart (tryboot.txt) → B' in p.inner_text('#route')
    assert p.evaluate('seen.length')==22
    p.evaluate("""window.bak={...store};
      store['tryboot.txt']=store['config.txt'];
      for (const key of Object.keys(store))if(key.startsWith('B/')&&!key.startsWith('B/bcm'))delete store[key]""")
    assert check_root()==[] and 'Reserve' in p.inner_text('#slots') and 'nicht zum Start benötigt' in p.inner_text('#advice')
    p.evaluate("window.store={...bak};window.absent='B'")
    assert check_root()==[] and 'frisch' in p.inner_text('#advice')
    p.evaluate("window.absent='';delete store['B/"+DTB+"']")
    assert check_root() and 'B/'+DTB in p.inner_text('#slots')
    assert p.locator('article').first.get_attribute('data-slot')=='B'
    p.evaluate("""store['A/bcm2712d0-rpi-5-b.dtb']=new Uint8Array(50);
       store['A/cmdline.txt']='zocko.slot=B';store['B/initramfs']='empty';store['B/kernel_2712.img']='empty';
       store['tryboot.txt']='unreadable'""")
    check_root()
    result=p.inner_text('#slots')
    assert all(t in result for t in ['DTB-Kopf ungültig','Startbereich falsch','Startarchiv auffällig','Kein ARM64-Kernel'])
    assert '→ ?' in p.inner_text('#route')
    for w,h in ((320,640),(640,360),(1280,720),(1920,1080)):
        p.set_viewport_size(dict(width=w,height=h))
        assert p.evaluate('document.documentElement.scrollWidth <= innerWidth'), w
    with tempfile.TemporaryDirectory() as work:
        folder=Path(work)/'B'
        folder.mkdir()
        (folder/'cmdline.txt').write_text('zocko.slot=B\n')
        p.locator('#files').set_input_files(folder)
        p.locator("#route").filter(has_text="Einzelprüfung").wait_for()
        assert p.locator('article').count()==1 and '9 von 10' in p.inner_text('#slots')
        assert len(list(folder.iterdir()))==1
        for key in p.evaluate("Object.keys(bak).filter(k=>k.startsWith('B/'))"):
            target=folder/key[2:]
            target.parent.mkdir(parents=True,exist_ok=True)
            if target.name=='cmdline.txt':continue
            if target.name=='kernel_2712.img':
                target.write_bytes(bytes(56)+b'ARMd'+bytes(1048576-60))
            elif target.name=='README':target.write_text('ZOCKO')
            else:target.write_bytes(bytes(p.evaluate('k=>Array.from(bak[k])',key)))
        p.locator('#files').set_input_files(folder)
        p.locator("#summary.ok").wait_for()
        assert p.locator('article').count()==1 and '10 Startdateien unauffällig' in p.inner_text('#slots')
    assert not errors,errors
    b.close()
    print('OK · local Pi SD check, A/B boot selection, missing or broken files, four sizes, folder fallback, no network')
