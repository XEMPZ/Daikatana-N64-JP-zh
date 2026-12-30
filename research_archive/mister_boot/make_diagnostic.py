"""Create a local diagnostic ROM from user-supplied original and v3.6 ROMs.
No game content is included by this utility. This is not a fix.
"""
from pathlib import Path
import argparse, hashlib, struct, sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src/common'))
from cic_crc import fix_n64_crc
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('original',type=Path)
ap.add_argument('translated',type=Path)
ap.add_argument('output',type=Path)
a=ap.parse_args()
original=bytearray(a.original.read_bytes())
if original[:4]==bytes.fromhex('37804012'):
    original[::2],original[1::2]=original[1::2],original[::2]
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha(original)=='d733debf3a38c643127d58e84b086f44948bd630bf6449030db8cea1ca51abf8'
data=bytearray(a.translated.read_bytes())
assert sha(data)=='f06653286631a3487906a2062928d1f8e2cc44c5e67bd8df81c95d17bd849a86'
off=0x801acc18-0x80184000
assert struct.unpack_from('>I',data,off)[0]==0x08000000|((0x801ad448>>2)&0x3ffffff)
data[off:off+8]=original[off:off+8]
crc=fix_n64_crc(data)
assert sha(data)=='673ecf3cf913ac4862f4075d42afc25e52761e139a1a037e5ebf8da0b34f3faa'
# Do not overwrite either input, nor any existing output.
with a.output.open('xb') as out: out.write(data)
print(sha(data),*(f'{i:08X}' for i in crc))
