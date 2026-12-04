#!/bin/sh
# Build gxp2glsl di host (g++ >= 13, C++23).
set -e
R=$(cd "$(dirname "$0")/../.." && pwd); T=$R/THIRD_PARTY; O=${1:-build_gxp2glsl}
mkdir -p "$O"
INC="-I$T/shim -I$T/vita3k/shader/include -I$T/vita3k/gxm/include -I$T/vita3k/features/include -I$T/vita3k/util/include -I$T/glslang -I$T/spirv-cross -I$T/fmt/include -DFMT_HEADER_ONLY"
SRC="$T/vita3k/shader/src/*.cpp $T/vita3k/shader/src/translator/*.cpp $T/vita3k/gxm/src/gxp.cpp $T/vita3k/gxm/src/textures.cpp $T/vita3k/gxm/src/attributes.cpp $T/vita3k/gxm/src/color.cpp \
 $T/glslang/SPIRV/SpvBuilder.cpp $T/glslang/SPIRV/disassemble.cpp $T/glslang/SPIRV/doc.cpp $T/glslang/SPIRV/InReadableOrder.cpp $T/glslang/SPIRV/Logger.cpp $T/glslang/SPIRV/SpvPostProcess.cpp \
 $T/spirv-cross/*.cpp $R/TOOLS/shader/gxp2glsl.cpp"
for f in $SRC; do ${CXX:-g++} -std=gnu++23 -O1 -w $INC -c "$f" -o "$O/$(basename "$f").o" & done; wait
${CXX:-g++} "$O"/*.o -o "$O/gxp2glsl"
echo "$O/gxp2glsl"
