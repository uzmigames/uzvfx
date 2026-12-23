#!/bin/sh
# usage: UZVFX_ASSETS=/Game/..,/Niagara/.. sh preview.sh <log name> [commandlet]; frames in Saved/preview, the GPU but no window
HERE="E:/UzmiGames/UzVFX/spikes/niagara-headless"
if [ "$2" = commandlet ]; then set -- "$1" -run=pythonscript -script="$HERE/preview.py" -AllowCommandletRendering
else set -- "$1" -ExecutePythonScript="$HERE/preview.py"; fi
LOG=$1; shift
"/w/UE_5.9/Engine/Binaries/Win64/UnrealEditor-Cmd.exe" "$HERE/NiagaraHeadless.uproject" "$@" \
  -unattended -nop4 -nosplash -RenderOffscreen -stdout -FullStdOutLogOutput > "$HERE/Saved/$LOG.log" 2>&1
echo "$LOG rc=$?"
