# blender -b --factory-startup -P addon/tests_fixer.py : what the window for fixing by hand does without a window: strokes, undo, files, places worth a look
import sys,os,tempfile,json
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'out'))
import bpy,numpy as np,liminal
from liminal import film,fixer
bad=0
def ok(c,t,x=''):
    global bad;bad+=not c;print('ok ' if c else 'BAD',t,x,flush=True)
bpy.ops.wm.read_factory_settings(use_empty=True);liminal.register();s=bpy.context.scene;f=s.liminal_film;x=s.liminal_fix;d=tempfile.mkdtemp(prefix='lim_fix_')
f.folder,f.start,f.length=d,11,200;s.frame_set(24);ok(fixer.now(s)==14,'the picture of the clip, not of the film',fixer.now(s))
fixer.S.update(open=True,marks={},undo=[],H=720);x.size=20
fixer.remember(s);fixer.stroke(s,(100,100),(200,100));m=fixer.S['marks'][0,14];n=int(m.sum());ok(abs(n-(100*40+3.14*400))<150 and m[100,150]==1 and m[130,150]==0,'a stroke is as wide as the brush',n)
x.paint='OUT';fixer.remember(s);fixer.stroke(s,(150,100),(150,100));ok(m[100,150]==-1 and m[100,110]==1,'taking out over it')
fixer.S['other']=True;fixer.remember(s);fixer.stroke(s,(150,100),(150,100));fixer.S.pop('other');ok(m[100,150]==1,'the other mouse button does the other thing')
fixer.stroke(s,(-50,-50),(5,5));fixer.stroke(s,(955,715),(2000,2000));ok(True,'half outside of the picture is fine')
fixer.forget();ok(fixer.S['marks'][0,14][100,150]==-1,'one stroke back');fixer.forget();fixer.forget();ok(not fixer.S['marks'],'and all of them')
p=os.path.join(d,'m.png');a=np.zeros((720,960),np.float32);a[10:20,30:40]=1;a[700:,:5]=-1;fixer.picture(a,p);im=bpy.data.images.load(p);v=np.array(im.pixels[:]).reshape(im.size[1],im.size[0],-1)[::-1,:,0]
ok(v[15,35]>.95 and v[710,2]<.05 and abs(v[300,300]-.5)<.02,'the mark is saved the right way up',(v[15,35],v[710,2],v[300,300]))
rows=[[k,1,.2+.0005*k] for k in range(20,120)]+[[k,1,.3] for k in range(125,201)];rows[40][2]=.12
g=fixer.doubts(rows,200);ok(g==[19,60,120,124],'worth a look: before and after somebody is there, and a jump in size',g)
c=os.path.join(d,'cutout');h=os.path.join(c,'by hand','123');os.makedirs(h);json.dump({'id':'123'},open(os.path.join(h,'what.json'),'w'));q=fixer.told(f);ok(len(q)==1 and q[0][1],'what was fixed is known')
json.dump({},open(os.path.join(c,'job.json'),'w'));os.utime(os.path.join(c,'job.json'),(4e9,4e9));ok(not fixer.told(f)[0][1],'after a new cutout it is an old fix, which can be done again');ok(fixer.LIMINAL_OT_fix.poll(bpy.context) is False,'no button without a cutout')
fixer.end();ok(not fixer.S.get('open'),'closed');liminal.unregister();liminal.register();ok(True,'off and on again')
print('TEST done,',bad,'bad')
