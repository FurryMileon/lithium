#!/usr/bin/env bash
# Usage: methods.sh LAUNCHER_DIR UNPACKED_CLEAN_VANILLA_SERVER OUTPUT_DIR LITHIUM_JAR
set -eu
here=$(cd "$(dirname "$0")" && pwd)
launcher=$(realpath "$1"); vanilla=$(realpath "$2"); out=$(realpath -m "$3"); mod=$(realpath "$4")
mkdir "$out"; mkdir "$out/boot" "$out/test" "$out/mods"; ln -s "$mod" "$out/mods/lithium.jar"
loader="$launcher/fabric-server-launch.jar"; mc="$vanilla/versions/26.3/server-26.3.jar"
libs=$(find "$vanilla/libraries" -name '*.jar' -printf ':%p'); cp="$mc:$loader$libs"
javac -cp "$loader" -d "$out/boot" "$here/ProbeBoot.java"
probe=${PROBE_CLASS:-Probe}
javac -cp "$cp:$mod" -d "$out/test" "$here/$probe.java"
cd "$out"; exec java -XX:ActiveProcessorCount=2 -Xmx768m -cp "$out/boot:$cp" ProbeBoot "$out/test" "$probe" >console.log 2>&1
