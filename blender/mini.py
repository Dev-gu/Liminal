# One sheet with a small preview of every surface, so the game can start before the big pictures have arrived. Order as in src/game/surf.js
import re,os
from PIL import Image
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__)));T=os.path.join(R,'assets','tex');s=open(os.path.join(R,'src','game','surf.js'),encoding='utf8').read()
names=[n for k in('SMALL','BIG') for n in re.findall(r"'(\w+)'",re.search(r"export const "+k+r"=\[(.*?)\]",s).group(1))]
for kind,flat in(('c',None),('n',(128,128,150))):
    im=Image.new('RGB',(1536,1536),flat or 0)
    for i,n in enumerate(names):
        p=os.path.join(T,f'{n}_{kind}.webp')
        if os.path.exists(p): im.paste(Image.open(p).convert('RGB').resize((256,256),Image.BOX),(i%6*256,i//6*256))
    im.save(os.path.join(T,f'mini_{kind}.webp'),quality=90)
print(len(names))
