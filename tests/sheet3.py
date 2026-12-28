# Puts pictures side by side: python tests/sheet3.py out.jpg columns width a.png b.png ...
import sys;from PIL import Image
o,c,w,*f=sys.argv[1:];c=int(c);w=int(w);I=[Image.open(x).convert('RGB') for x in f];h=max(int(i.height*w/i.width) for i in I);S=Image.new('RGB',(c*w,-(-len(I)//c)*h))
for k,i in enumerate(I): S.paste(i.resize((w,int(i.height*w/i.width)),Image.LANCZOS),(k%c*w,k//c*h))
S.save(o,quality=90)
