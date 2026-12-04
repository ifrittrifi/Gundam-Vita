// gxp2glsl.cpp — ekstrak semua program GXP dari sebuah file (eboot/chunk) lalu translasi ke GLSL
// memakai shader recompiler Vita3K (THIRD_PARTY/vita3k, GPL-2.0).
// Pemakaian: gxp2glsl <file> <folder_output> [--quiet]
// Hint default: tanpa atribut vertex khusus, color format default, tekstur format default.
// Shader final di runtime dibuat ulang dengan hint sebenarnya (format atribut/tekstur dari state GXM).
#include <shader/spirv_recompiler.h>
#include <gxm/types.h>
#include <features/state.h>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <filesystem>
#include <vector>
#include <string>

int main(int argc, char **argv) {
    if (argc < 3) { std::fprintf(stderr, "pakai: gxp2glsl <file> <out>\n"); return 1; }
    std::ifstream f(argv[1], std::ios::binary);
    std::vector<uint8_t> b((std::istreambuf_iterator<char>(f)), {});
    std::filesystem::create_directories(argv[2]);
    FeatureState feat;               // default: tanpa interlock/texture barrier; direct_fragcolor=false
    feat.direct_fragcolor = false;
    int found = 0, ok = 0, fail = 0, nv = 0, nf = 0;
    std::ofstream idx(std::string(argv[2]) + "/index.tsv");
    for (size_t i = 0; i + 16 < b.size(); i++) {
        if (std::memcmp(&b[i], "GXP\0", 4)) continue;
        const SceGxmProgram *p = reinterpret_cast<const SceGxmProgram *>(&b[i]);
        if (p->size < 64 || i + p->size > b.size() || p->major_version != 1) continue;
        found++;
        std::vector<uint8_t> copy(b.begin() + i, b.begin() + i + p->size);   // salinan selaras
        const SceGxmProgram &prog = *reinterpret_cast<const SceGxmProgram *>(copy.data());
        char name[64]; std::snprintf(name, sizeof name, "%08zx_%s", i, prog.is_vertex() ? "v" : "f");
        prog.is_vertex() ? nv++ : nf++;
        shader::Hints hints{};
        std::vector<SceGxmVertexAttribute> attrs;
        hints.attributes = &attrs;
        hints.color_format = SCE_GXM_COLOR_FORMAT_A8B8G8R8;
        for (auto &t : hints.vertex_textures) t = SCE_GXM_TEXTURE_FORMAT_U8U8U8U8_ABGR;
        for (auto &t : hints.fragment_textures) t = SCE_GXM_TEXTURE_FORMAT_U8U8U8U8_ABGR;
        try {
            auto g = shader::convert_gxp(prog, name, feat, shader::Target::GLSLOpenGL, hints);
            if (g.glsl.empty()) { fail++; idx << name << "\t" << p->size << "\tKOSONG\n"; continue; }
            std::ofstream(std::string(argv[2]) + "/" + name + ".glsl") << g.glsl;
            std::ofstream(std::string(argv[2]) + "/" + name + ".gxp", std::ios::binary).write((const char *)copy.data(), copy.size());
            ok++; idx << name << "\t" << p->size << "\tOK\n";
        } catch (const std::exception &e) {
            fail++; idx << name << "\t" << p->size << "\tGAGAL " << e.what() << "\n";
        }
        i += p->size - 1;
    }
    std::printf("GXP ditemukan: %d (vertex %d, fragment %d), GLSL ok: %d, gagal: %d\n", found, nv, nf, ok, fail);
    return fail ? 2 : 0;
}
