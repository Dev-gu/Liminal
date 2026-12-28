# Builds every Still Life at full quality, two at a time.
cd "$(dirname "$0")/.."; B="/c/Program Files/Blender Foundation/Blender 4.3/blender.exe"; mkdir -p "$TEMP/shot"; export SHOT="$(cygpath -w "$TEMP/shot")"
one(){ "$B" -b --factory-startup --python blender/people.py -- $1 > "$TEMP/p_$1.log" 2>&1; grep -E "Error|SAVED|done" "$TEMP/p_$1.log" | sed "s/^/$1 /"; }
if [ -n "$1" ]; then for w in $1; do one $w & if [ $(jobs -r | wc -l) -ge 2 ]; then wait -n; fi; done; wait; else one father & one mother & wait; one worker & one aunt & wait; one tall; fi
python tests/sheet2.py shots/people.jpg 6 420 "$TEMP"/shot/P_*.png
