# blender -b --factory-startup -P addon/tests_close.py : work in the background ends with Blender, with the file, and by a button. No cutout is made: a stand-in that holds a file open takes its place
import bpy,sys,os,time,subprocess,tempfile,json,shutil
here=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,os.path.join(here,'out'));import liminal;from liminal import film as F
HELP='''import sys,time,subprocess,os,json
a=sys.argv[1]
if len(sys.argv)<3:subprocess.Popen([sys.executable,'-I',__file__,a,'child'])
f=open(os.path.join(a,'child' if len(sys.argv)>2 else 'held'),'w');f.write(str(os.getpid()));f.flush();time.sleep(120)'''
def start(d):
    os.makedirs(d,exist_ok=True);h=os.path.join(os.path.dirname(d),'help.py');open(h,'w').write(HELP);F.begin('cutout',[h,d],d,None,(h,))
    t=time.time()
    while time.time()-t<20 and not all(os.path.exists(os.path.join(d,n)) and os.path.getsize(os.path.join(d,n)) for n in ('held','child')):time.sleep(.1)
def free(d,wait=6):
    t=time.time()
    while time.time()-t<wait:
        try:shutil.rmtree(d);return True
        except OSError:time.sleep(.2)
    return False
liminal.register();A=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
if A:  # the Blender that gets closed
    start(A[1]);print('READY',flush=True)
    if A[0]=='quit':sys.exit()  # the way Blender itself ends without a window
    if A[0]=='crash':os._exit(3)
    time.sleep(60)
bad=0
def ok(n,c,*x):
    global bad;bad+=not c;print('TEST','ok  ' if c else 'FAIL',n,*x,flush=True)
D=tempfile.mkdtemp(prefix='limclose');d=os.path.join(D,'cutout')
start(d);ok('the helper runs and holds its files',F.JOB['proc'].poll() is None)
if sys.platform=='win32':ok('so the folder cannot be deleted',not free(d,.5))
q=F.JOB['proc'];bpy.ops.wm.read_homefile(use_empty=True,use_factory_startup=False);ok('another file: it ends',q.poll() is not None and not F.JOB);ok('with all it started, and the folder can be deleted',free(d))
start(d);q=F.JOB['proc'];ok('a second one starts after that',q.poll() is None);bpy.ops.liminal.halt();ok('the button ends it',q.poll() is not None and not F.JOB and F.JOB_LAST['text']=='Stopped');ok('and frees the folder',free(d))
F.begin('fetch',['-c','import time;time.sleep(60)'],d,None);q=F.JOB['proc'];bpy.ops.wm.read_homefile(use_empty=True,use_factory_startup=False);ok('getting the AI files goes on in another file',q.poll() is None and F.JOB);F.end_work();ok('until it is stopped',q.poll() is not None and free(d))
h=os.path.join(D,'fast.py');open(h,'w').write("import json,sys;json.dump({'done':True},open(sys.argv[1]+'/progress.json','w'))");after=[]
for k in (1,2):F.begin('cutout',[h,d],d,lambda:after.append(1),(h,));F.wait();ok('finished work is taken up' if k==1 else 'and not done twice',len(after)==k and not F.LEASH)
free(d)
def other(how):
    return subprocess.Popen([bpy.app.binary_path,'-b','--factory-startup','-P',os.path.abspath(__file__),'--',how,d],stdout=subprocess.PIPE,text=True)
for how,text in (('quit','Blender is closed'),('crash','Blender crashes'),('kill','Blender is ended in the Task Manager')):
    p=other(how);line=''
    for line in p.stdout:
        if 'READY' in line:break
    if how=='kill':p.kill()
    p.wait(30);held=os.path.exists(os.path.join(d,'child'));ok(text+': the folder can be deleted',held and 'READY' in line and free(d))
shutil.rmtree(D,ignore_errors=True);liminal.unregister();print('TEST done,',bad,'bad')
