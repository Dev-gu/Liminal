# Pictures of models from one file, side by side: bash blender/look.sh props2.py out.jpg [columns] [names...]
cd "$(dirname "$0")/.."; B="/c/Program Files/Blender Foundation/Blender 4.3/blender.exe"; F=$1; OUT=$2; COL=${3:-9}; shift 3; mkdir -p "$TEMP/shot2"; export SHOT="$(cygpath -w "$TEMP/shot2")"; rm -f "$TEMP"/shot2/*
N=("$@"); [ ${#N[@]} -eq 0 ] && N=($(grep -A1 '^@model' blender/$F | grep -oP '(?<=^def )\w+')); P=5
for k in $(seq 0 $((P-1))); do G=(); for i in "${!N[@]}"; do [ $((i%P)) -eq $k ] && G+=("${N[$i]}"); done; [ ${#G[@]} -gt 0 ] && (timeout 170 "$B" -b --factory-startup --python blender/props.py -- "${G[@]}" > "$TEMP/look_$k.log" 2>&1) & done; wait
grep -hE "Error|props[0-9]*.py\", line" "$TEMP"/look_*.log | sort | uniq -c | head -20; L=(); for n in "${N[@]}"; do [ -f "$TEMP/shot2/$n.png" ] && L+=("$TEMP/shot2/$n.png") || echo "missing $n"; done; python tests/sheet3.py "$OUT" $COL 210 "${L[@]}"; echo "${N[@]}"
