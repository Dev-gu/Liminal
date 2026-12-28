# Draft-quality test pictures: bash blender/try.sh "father plain" mother ...   (each word group is one run)
cd "$(dirname "$0")/.."; B="/c/Program Files/Blender Foundation/Blender 4.3/blender.exe"; mkdir -p "$TEMP/shot"; export SHOT="$(cygpath -w "$TEMP/shot")"; rm -f "$TEMP"/shot/P_*
for w in "$@"; do (timeout 100 "$B" -b --factory-startup --python blender/people.py -- $w ${FULL:-quick} > "$TEMP/p_${w%% *}.log" 2>&1) & done; wait
for w in "$@"; do echo "== $w"; grep -E "Error|line [0-9]+|SAVED|done" "$TEMP/p_${w%% *}.log" | tail -7; done; python tests/sheet2.py shots/people.jpg 3 640 "$TEMP"/shot/P_*.png
