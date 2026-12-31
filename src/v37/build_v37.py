"""Build the exact v3.7/WB2R2 IPS and private ROM against a legal clean JP ROM.
Dependencies: numpy, capstone, Pillow, fontTools; user supplies both fonts.
Usage: python src/v37/build_v37.py CLEAN_ROM --ms-gothic FONT.TTC --zgdh FONT.TTF --out DIRECTORY
"""
import argparse, inspect, sys, json, struct, hashlib, types, re
from pathlib import Path
import numpy as np
from capstone import *
REPO=Path(__file__).resolve().parents[2]
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument("original",type=Path)
ap.add_argument("--ms-gothic",type=Path,required=True)
ap.add_argument("--zgdh",type=Path,required=True)
ap.add_argument("--out",type=Path,required=True)
args=ap.parse_args()
sys.dont_write_bytecode=True
sys.path[:0]=[str(REPO/"patch"),str(REPO/"src/common")]
from apply_patch import apply_ips,to_z64
from cic_crc import compute_n64_crc,fix_n64_crc
import mips_hook
sys.path.insert(0,str(REPO/"src/v36"))
import side_label_hook_v35 as sl
font_file=REPO/"src/v3/font_hybrid.py"
font_src=font_file.read_text(encoding="utf8")
font_src=re.sub(r"^MSG_FONT = .*",lambda _: "MSG_FONT = "+repr(str(args.ms_gothic.resolve())),font_src,count=1,flags=re.M)
font_src=re.sub(r"^ZGDH_FONT = .*",lambda _: "ZGDH_FONT = "+repr(str(args.zgdh.resolve())),font_src,count=1,flags=re.M)
fonts=types.ModuleType("font_hybrid_local")
exec(compile(font_src,str(font_file),"exec"),fonts.__dict__)
sha=lambda b:hashlib.sha256(b).hexdigest()
def save(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        if path.read_bytes()!=data: raise ValueError(f"Different file exists: {path}")
    else:
        with path.open("xb") as f:f.write(data)
def diff(x,y):return np.flatnonzero(np.frombuffer(x,"u1")!=np.frombuffer(y,"u1"))
def ips(clean,out):
    idx=diff(clean,out)
    data=bytearray(b"PATCH"); records=0
    for run in np.split(idx,np.where(np.diff(idx)>6)[0]+1):
        start,end=int(run[0]),int(run[-1])+1
        while start<end:
            if start==0x454F46:start-=1
            stop=min(end,start+65535)
            data+=start.to_bytes(3,"big")+struct.pack(">H",stop-start)+out[start:stop]
            records+=1; start=stop
    data+=b"EOF"
    assert apply_ips(clean,data)==out
    return bytes(data),records,len(idx)
def jal(va):return struct.pack(">I",0xc000000|((va>>2)&0x3ffffff))
clean=to_z64(args.original.read_bytes())
assert sha(clean)=="d733debf3a38c643127d58e84b086f44948bd630bf6449030db8cea1ca51abf8"
orig=bytearray(apply_ips(clean,(REPO/"patch/Daikatana_JP_zh_v3.6.ips").read_bytes()))
assert sha(orig)=="f06653286631a3487906a2062928d1f8e2cc44c5e67bd8df81c95d17bd849a86"
for off,size in ((0x292d8,128),(0x294c0,6144)):
    assert orig[off:off+8]==jal(0x8018bb80)+struct.pack(">I",0x24050000|size)
    orig[off:off+4]=jal(0x8018bcb0)
fix_n64_crc(orig)
b=bytes(orig)
assert sha(b)=="cc2eea940a6abc20d40367e06f2d41a80d306dc03d1d8c0120e750c5d05aac2d"
assert __debug__ and len(sl.SIDE_LABELS)==107
start=0xfb0000
aux=0xb68
assert not any(b[start+aux:start+0x1100])
assert b[0xfb1800:0xfc0000]==b'\xff'*0xe800
out=bytearray(b)
bank=0xf85000
nextid=(0xfb1800-bank)//128
ids={}
def glyph(ch,sz):
    global nextid
    key=(ch,sz)
    if key in ids:return ids[key]
    if nextid%192==191: nextid+=1
    index=nextid
    nextid+=1
    assert nextid<=1888
    tile=np.zeros((16,16),dtype='uint8')
    # The high-game viewport doubles X on output. Use the 10px strike's
    # actual 9-column ink, retaining each column and repeating rows offline.
    mask,source=fonts.render_hybrid_mask(ch,10 if sz==14 else sz)
    if ch=='狀' and sz in (10,14):
        mask=np.array([[int(c) for c in row] for row in [
            '0000000000','0101001010','1101001000','0101001000','1101111110',
            '0101001000','0101010100','1101010100','0101100010','0101100010']],dtype=np.uint8)
    assert mask.any(),(ch,sz)
    if sz==14:
        ys,xs=np.nonzero(mask)
        ink=mask[ys.min():ys.max()+1,xs.min():xs.max()+1]
        assert ink.shape[1]<=9,(ch,ink.shape)
        tile[:14,:ink.shape[1]]=ink[((np.arange(14)*2+1)*len(ink))//28]*15
    else:
        tile[:sz,:sz]=mask*15
    off=bank+128*index
    out[off:off+128]=fonts.pack_i4(tile)
    ids[key]=fonts.encode_2byte(index)
    return ids[key]
pointers=bytearray(4*107)
strings=bytearray()
seen={}
def pool(zh,sz):
    s=b''.join(glyph(c,sz) if ord(c)>127 else c.encode() for c in zh)+b'\0'
    if s not in seen:
        seen[s]=aux+len(pointers)+len(strings)
        strings.extend(s)
    return seen[s]
dense=set(range(35,40))|{41,42,43,45,72}
game=set(range(4))|{6,15,16}|set(range(25,32))|set(range(33,40))|{41,42,43}|set(range(45,64))|set(range(69,79))|set(range(100,107))
for i,(pat,_,_,_,_,zh) in enumerate(sl.SIDE_LABELS):
    en,orig=struct.unpack_from('>HH',b,start+8+i*8)
    assert b[start+en:b.index(0,start+en)].decode()==pat
    if i not in game:continue
    lo=pool(zh,10 if i in dense else 12)
    hi=pool(zh,14)
    struct.pack_into('>HH',pointers,i*4,lo,hi)
return12=pool('返回',12)
header10=pool('設定',10)
extra=pointers+strings
assert aux+len(extra)<=0x1100
out[start+aux:start+aux+len(extra)]=extra
# Inject at assembler labels, retaining the stock parser, trampoline, DL cursor handling,
# register frame, tint logic and all non-game geometry.
src=inspect.getsource(sl.assemble_side_hook)
assert sl.assemble_side_hook()==b[start+0x1100:start+0x1100+1204]
def replace(old,new):
    global src
    assert src.count(old)==1,old
    src=src.replace(old,new)
replace('    # Draw original English string FIRST',r'''
    # Custom layout only at Game's centered row call, with pause state 0 or 1.
    # 0=ordinary, 1=pause, 2=dense option, 3=option header.
    a.sw("$zero",4,"$sp")
    a.li32("$t1",0x802324fc)
    a.bne("$ra","$t1","english")
    a.lui("$t1",0x801e)
    a.lw("$t2",-0x7ad8,"$t1")
    a.addiu("$t2","$t2",-10)
    a.bnez("$t2","english")
    a.lui("$t1",0x801f)
    a.lhu("$t2",-0x2d1a,"$t1")
    a.beqz("$t2","rowflag")
    a.addiu("$t3","$zero",1)
    a.bne("$t2","$t3","english")
    a.addiu("$t3","$zero",3)
    a.addiu("$t2","$zero",37)
    a.beq("$s5","$t2","header")
    a.addiu("$t2","$zero",90)
    a.bne("$s5","$t2","optrow")
    a.nop()
    a.label("header")
    a.addiu("$t1","$zero",124)
    a.b("rowflag")
    a.sw("$t1",0x10,"$t0")
    a.label("optrow")
    a.addiu("$t3","$zero",2)
    a.addiu("$t1","$s4",-14)
    a.sw("$t1",0x10,"$t0")
    # Low English rows move from y=50+9n to 50+10n, retaining the text.
    a.lui("$t1",0x801e)
    a.lw("$t2",-0x7acc,"$t1")
    a.lui("$t1",0x4000)
    a.and_("$t2","$t1","$t2")
    a.bnez("$t2","rowflag")
    a.addiu("$t2","$s5",-50)
    a.sll("$t1","$t2",3)
    a.subu("$t1","$t1","$t2")
    a.addiu("$t1","$t1",16)
    a.srl("$t1","$t1",6)
    a.addu("$t1","$s5","$t1")
    a.sw("$t1",0x14,"$t0")
    a.sw("$t1",0,"$sp")
    a.label("rowflag")
    a.sw("$t3",4,"$sp")
    a.label("english")
''')
replace('    a.beqz("$s0", "ret_only")','''    a.lui("$t0",0x801c)
    a.sw("$s4",0x6a58,"$t0")
    a.sw("$s5",0x6a5c,"$t0")
    a.beqz("$s0", "ret_only")''')
a=src.index('    # 1.0x in hires')
z=src.index('    a.bnez("$s3", "ew_16")',a)
src=src[:a]+r'''
    # Select alternate encoded string. Each pair of offsets belongs to one
    # WB2 pattern. Keep plain 640x480 menus and stock level-name logic intact.
    a.move("$v1","$zero")
    a.lui("$t4",0x3f80)
    a.beqz("$s3","small_check")
    a.lui("$t3",0x801e)
    a.lw("$t3",-0x7ad8,"$t3")
    a.addiu("$t3","$t3",-10)
    a.bnez("$t3","sc_hires")
    a.nop()
    a.label("small_check")
    a.li32("$t3",0x80183804)
    a.subu("$t3","$s2","$t3")
    a.srl("$t3","$t3",1)
    a.sll("$t5","$s3",1)
    a.addu("$t3","$t3","$t5")
    a.lui("$t5",0x8018)
    a.addu("$t3","$t3","$t5")
    a.lhu("$t3",0x4368,"$t3")
    a.beqz("$t3","no_alt")
    a.lw("$a3",4,"$sp")
    a.addiu("$v1","$s3",1)
    a.bnez("$s3","use_alt")
    a.addiu("$t5","$zero",3)
    a.bne("$a3","$t5","not_header")
    a.addiu("$t5","$zero",1)
    a.b("use_alt")
    a.addiu("$t3","$zero",HEADER10)
    a.label("not_header")
    a.bne("$a3","$t5","use_alt")
    a.addiu("$t5","$zero",LOW_RETURN)
    a.bne("$t3","$t5","use_alt")
    a.nop()
    a.addiu("$t3","$zero",RETURN12)
    a.label("use_alt")
    a.li32("$t5",0x80183800)
    a.addu("$t3","$t5","$t3")
    a.sw("$t3",0x0c,"$sp")
    a.b("half_offset")
    a.nop()
    a.label("no_alt")
    a.bnez("$s3","sc_hires")
    a.nop()
    a.lui("$t4",0x3f00)
    a.label("half_offset")
    a.emit(a._r(0,"$zero","$t1","$t1",1,3))
    a.label("sc_hires")
''' + src[z:]
replace('    a.addiu("$t3", "$zero", 2)\n    a.beq("$t0", "$t3", "pos_below")',r'''
    a.beqz("$v1","normal_pos")
    a.addiu("$t3","$zero",1)
    a.beq("$a3","$t3","pause_col")
    a.addiu("$t3","$zero",3)
    a.beq("$a3","$t3","header_col")
    a.addiu("$t3","$zero",2)
    a.beq("$t0","$t3","pos_below")
    a.addu("$t8","$s4","$t6")
    a.addiu("$t8","$t8",5)
    a.addu("$t8","$t8","$t1")
    a.addu("$t9","$s5","$t2")
    a.bne("$a3","$t3","check_value")
    a.nop()
    a.bnez("$s3","pos_done")
    a.addiu("$t8","$t8",-14)
    a.b("pos_done")
    a.lw("$t9",0,"$sp")
    a.label("check_value")
    # Four stick-type translations must clear the right arrow.
    a.addiu("$t3","$s2",-(0x3804+48*8))
    a.andi("$t3","$t3",65535)
    a.sltiu("$at","$t3",32)
    a.beqz("$at","check_pickup")
    a.nop()
    a.b("pos_done")
    a.addiu("$t8","$zero",244)
    a.label("check_pickup")
    # Long pickups get a separate, centered caption rather than clipping.
    a.li32("$t3",0x80056300)
    a.subu("$t3","$s0","$t3")
    a.sltiu("$at","$t3",0x41)
    a.beqz("$at","pos_done")
    a.sltiu("$at","$t8",246)
    a.bnez("$at","pos_done")
    a.nop()
    a.addiu("$t8","$zero",148)
    a.beqz("$s3","pos_done")
    a.addiu("$t9","$t9",13)
    a.b("pos_done")
    a.addiu("$t9","$t9",5)
    a.label("pause_col")
    a.addiu("$t8","$zero",214)
    a.b("pos_done")
    a.move("$t9","$s5")
    a.label("header_col")
    a.addiu("$t8","$zero",178)
    a.b("pos_done")
    a.move("$t9","$s5")
    a.label("normal_pos")
    a.addiu("$t3", "$zero", 2)
    a.beq("$t0", "$t3", "pos_below")''')
replace('    a.label("pos_done")',r'''    a.label("pos_done")
    # Spacing is a signed output-space expansion applied after each bitmap.
    a.lui("$t5",0x801b)
    a.lh("$t3",0x4a58,"$t5")
    a.sw("$t3",8,"$sp")
    a.move("$t6","$t4")
    a.beqz("$v1","store_pos")
    a.addiu("$t3","$zero",2)
    a.beq("$v1","$t3","game_hi")
    a.nop()
    a.sltiu("$at","$a3",2)
    a.beqz("$at","tight_low")
    a.addiu("$t3","$zero",-4)
    a.b("spacing")
    a.addiu("$t9","$t9",-2)
    a.label("tight_low")
    a.addiu("$t3","$zero",-6)
    a.b("spacing")
    a.addiu("$t9","$t9",-1)
    a.label("game_hi")
    a.addiu("$t3","$zero",-6)
    a.addiu("$t9","$t9",1)
    a.label("spacing")
    a.sh("$t3",0x4a58,"$t5")
    a.label("store_pos")''')
replace('    a.sw("$t4", 0x1C, "$t0")','    a.sw("$t6", 0x1C, "$t0")')
replace('    a.label("restore_g")','''    a.label("restore_g")
    a.lui("$t5",0x801b)
    a.lw("$t3",8,"$sp")
    a.sh("$t3",0x4a58,"$t5")''')
ns=dict(vars(sl),LOW_RETURN=struct.unpack_from('>H',pointers,72*4)[0],RETURN12=return12,HEADER10=header10)
exec(src,ns)
code=ns['assemble_side_hook']()
assert len(code)<=0x700 and code[:4]==b[0xfb1100:0xfb1104]
out[0xfb1100:0xfb1800]=code.ljust(0x700,b'\0')
assert out[:0xfb0000]==b[:0xfb0000] and out[0xfc0000:]==b[0xfc0000:]
assert compute_n64_crc(out)==struct.unpack_from('>II',out,16)
patch,records,n=ips(clean,out)
assert apply_ips(clean,patch)==out
label="v3.7"
stem=args.out/"Daikatana_JP_zh_v3.7"
assert sha(out)=="8ff0ab1271f01f1c1bc052cbe19b25c0d2ce351c272dd3395f6dd16b3b83256c", "Different font rasterizer or source input"
assert sha(patch)=="938ca4deb21a25e113d0581ea31d34f8d183fe51d155b9d571f9d954aa7a79e3"
save(stem.with_name(stem.name+".ips"),patch)
save(stem.with_name(stem.name+".z64"),out)
print(label,sha(out),sha(patch))
