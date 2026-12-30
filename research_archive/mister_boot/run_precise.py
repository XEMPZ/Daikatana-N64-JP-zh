"""Replay title/menu test on local original, v3.6, and diagnostic ROMs.
Requires Mupen64Plus 2.6.0, Angrylion Plus, CXD4 and repository script input plugin.
"""
from pathlib import Path
import argparse, hashlib, os, subprocess, time, json
ap=argparse.ArgumentParser(description=__doc__)
for name in ('original','v36','bypass','exe','datadir','plugins','out'):
    ap.add_argument('--'+name,required=True,type=Path)
a=ap.parse_args()
for name in ('original','v36','bypass','exe','datadir','plugins','out'):
    setattr(a,name,getattr(a,name).resolve())
a.out.mkdir(parents=True,exist_ok=False)
results=[]
for name in ('original','v36','bypass'):
    d=a.out/name
    d.mkdir()
    cfg=d/'cfg'; cfg.mkdir()
    saves=d/'saves'; saves.mkdir()
    shots=d/'screens'; shots.mkdir()
    rom=d/'game.z64'
    raw=bytearray(getattr(a,name).read_bytes())
    if raw[:4]==bytes.fromhex('37804012'):
        raw[::2],raw[1::2]=raw[1::2],raw[::2]
    rom.write_bytes(raw)
    inp=d/'input.txt'
    inp.write_text('850 880 A 0 0\n1050 1080 A 0 0\n',encoding='ascii')
    log=d/'input.log'
    env=os.environ.copy()
    env.update(M64P_INPUT_SCRIPT=str(inp),M64P_INPUT_LOG=str(log),M64P_INPUT_PAK='2',M64P_INPUT_PORT='0')
    cmd=[str(a.exe),'--configdir',str(cfg),'--datadir',str(a.datadir),'--nospeedlimit','--noosd','--nosaveoptions','--windowed','--emumode','0','--gfx',str(a.plugins/'mupen64plus-video-angrylion-plus.dll'),'--rsp',str(a.plugins/'mupen64plus-rsp-cxd4.dll'),'--input',str(a.plugins/'mupen64plus-input-script.dll'),'--audio','dummy','--sshotdir',str(shots),'--testshots','240,315,390,500,650,900','--resolution','640x480','--set',f'Core[SaveSRAMPath]={saves}','--set','Core[DisableExtraMem]=False',str(rom)]
    t=time.time()
    try:
        res=subprocess.run(cmd,cwd=a.exe.parent,env=env,capture_output=True,timeout=240)
        output=res.stdout+res.stderr; code=res.returncode
    except subprocess.TimeoutExpired as e:
        output=(e.stdout or b'')+(e.stderr or b'');code='timeout'
    (d/'emulator.log').write_bytes(output)
    results.append({'name':name,'sha256':hashlib.sha256(raw).hexdigest(),'returncode':code,'elapsed':round(time.time()-t,2),'shots':[p.name for p in sorted(shots.glob('*.png'))]})
    (a.out/'report.json').write_text(json.dumps(results,indent=2))
print(json.dumps(results,indent=2))
