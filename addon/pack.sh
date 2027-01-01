# bash addon/pack.sh : the add-on as one zip Blender can install, in addon/out
BL="/c/Program Files (x86)/Steam/steamapps/common/Blender/blender.exe"; cd "$(dirname "$0")"; node build.mjs && find out/liminal -name __pycache__ -type d -prune -exec rm -r {} + ; python slim.py out/liminal; cp README.md out/liminal/README.md
"$BL" --command extension validate "$(cygpath -m "$PWD")/out/liminal" 2>&1 | tail -3; "$BL" --command extension build --source-dir "$(cygpath -m "$PWD")/out/liminal" --output-filepath "$(cygpath -m "$PWD")/out/liminal-blender.zip" 2>&1 | tail -2; ls -la out/*.zip
