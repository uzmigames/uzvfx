#!/bin/sh
# usage: [UZVFX_NAME=.. UZVFX_SKIP=a,b UZVFX_READ=1 UZVFX_OUT=file] sh run.sh <log name>; runs probe.py in the editor commandlet, no window, no GPU
HERE="E:/UzmiGames/UzVFX/spikes/niagara-headless"
"/w/UE_5.9/Engine/Binaries/Win64/UnrealEditor-Cmd.exe" "$HERE/NiagaraHeadless.uproject" -run=pythonscript -script="$HERE/probe.py" \
  -unattended -nop4 -nosplash -NullRHI -stdout -FullStdOutLogOutput > "$HERE/Saved/$1.log" 2>&1
echo "$1 rc=$?"
