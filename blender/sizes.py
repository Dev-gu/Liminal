# How big every object is, for the world builder: python blender/sizes.py
import json,struct
b=open('assets/props.bin','rb').read();n=struct.unpack('<I',b[4:8])[0];h=json.loads(b[8:8+n])
open('src/game/sizes.js','w',newline='\n').write('// Made by blender/sizes.py from assets/props.bin: [x0, y0, z0, x1, y1, z1] of every object, in metres\nexport const SIZES={'+',\n'.join(f"{k}:[{','.join(str(round(v,2)) for v in m['lo']+[a+c for a,c in zip(m['lo'],m['span'])])}]" for k,m in h['models'].items())+'};\n')
