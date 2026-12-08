#!/usr/bin/env python3
"""Salin runtime referensi (SenranEV) ke folder baru dan sesuaikan alamat/nama untuk PCSE00915.

Pemakaian: python3 port_runtime.py <vendor/senran> <folder_baru> <folder_link>
Tiap penggantian wajib kena; bila tidak, skrip gagal (referensi berubah).
"""
import hashlib
import os, re, shutil, sys

FIBER = {"80445%03X" % o: "80481%03X" % o for o in (0x000, 0x064, 0x098, 0x0B0, 0x0E4, 0x124, 0x128, 0x148, 0x05D)}
# wrapper malloc/free/calloc/realloc/memalign di libc (dari ekspor modul libc dump ini)
ALLOC = {"8032A9C4": "8032BA18", "8032A9D4": "8032BA28", "8032A9E4": "8032BA38",
         "8032A9F4": "8032BA48", "8032AA04": "8032BA58"}


def patch(path, table):
    s = open(path, encoding="utf-8").read()
    hit = 0
    for old, new in table.items():
        s, n = re.subn(old, new, s, flags=re.I)
        hit += n
    if not hit:
        raise SystemExit("tidak ada yang diganti di " + path)
    open(path, "w", encoding="utf-8").write(s)


def exact(path, old, new):
    s = open(path, encoding="utf-8").read()
    if s.count(old) != 1:
        raise SystemExit("penggantian harus kena tepat sekali di " + path)
    open(path, "w", encoding="utf-8").write(s.replace(old, new))


def cut(path, begin, end, new=""):
    """Ganti teks dari penanda `begin` (ikut) sampai penanda `end` (tidak ikut)."""
    s = open(path, encoding="utf-8").read()
    if s.count(begin) != 1 or s.find(end, s.find(begin) + len(begin)) < 0:
        raise SystemExit("penanda potongan tidak cocok di " + path + ": " + begin)
    a = s.index(begin)
    b = s.index(end, a + len(begin))
    open(path, "w", encoding="utf-8").write(s[:a] + new + s[b:])


def remove_cheats(out):
    """Buang seluruh menu cheat milik Senran (alamat dan format save-nya tidak berlaku untuk Gundam)."""
    sw = os.path.join(out, "SOURCE", "PLATFORM", "switch")
    for path in (os.path.join(out, "TOOLS", "recomp", "hle", "hle_cheat_ninpou.c"),
                 os.path.join(sw, "switch_cheat.c"), os.path.join(sw, "switch_cheat_profile.h")):
        os.remove(path)
    setup = os.path.join(sw, "switch_setup.c")
    exact(setup, "enum { DISPLAY, PERFORMANCE, CHEAT, DIAGNOSTICS,", "enum { DISPLAY, PERFORMANCE, DIAGNOSTICS,")
    exact(setup, '"PERFORMANCE", "CHEAT", ', '"PERFORMANCE", ')
    cut(setup, '    { "max_zeni", 0, CHEAT,', '    { "profil_pc",')
    cut(setup, "static float health_regen = 0.0f;", "static float resolution = ")
    cut(setup, "float switch_config_health_regen(void)", "\n/* -1 = tidak dikenali */")
    cut(setup, "        if (group == CHEAT) {", "        if (group == DISPLAY) {")
    exact(setup, "int seen_resolution = 0, seen_regen = 0, seen_interval = 0, old_format = 0;",
          "int seen_resolution = 0, old_format = 0;")
    # config.ini lama yang masih memuat bagian cheat ditulis ulang tanpa bagian itu
    cut(setup, "            /* nama lama: nilainya dipakai,", '            if (!strcmp(key, "resolution")) {',
        """            if (!strcmp(key, "max_zeni") || !strcmp(key, "unlock_everything") || !strcmp(key, "unlimited_ultimate") ||
                !strcmp(key, "cheat_dump") || !strncmp(key, "health_regen", 12)) { old_format = 1; continue; }
""")
    cut(setup, '            if (!strcmp(key, "health_regen_interval")) {', "            for (unsigned i = 0; i < CONFIG_COUNT; i++) {\n                if")
    exact(setup, "int incomplete = !seen_resolution || !seen_regen || !seen_interval;", "int incomplete = !seen_resolution;")
    cut(setup, '    fprintf(stderr, "[config] health_regen=%g', "}\n")
    cut(setup, "    {\n        void switch_cheat_save(", "    u64 total = 0, used = 0;")
    cut(os.path.join(sw, "switch_input.c"), "/* L3 + R3 (kedua stik ditekan) = dump", "int switch_cheat_combo(void)")
    s = open(os.path.join(sw, "switch_input.c"), encoding="utf-8").read()
    s, n = re.subn(r"int switch_cheat_combo\(void\) \{[^\n]*\}\n", "", s)
    if n != 1:
        raise SystemExit("switch_cheat_combo tidak ditemukan")
    open(os.path.join(sw, "switch_input.c"), "w", encoding="utf-8").write(s)
    screen = os.path.join(out, "THIRD_PARTY", "vita3k", "renderer", "src", "vulkan", "screen_renderer.cpp")
    cut(screen, 'extern "C" int switch_config(const char *key);', "#endif")
    cut(screen, "    {   // cheat_dump (bawaan false)", "#endif")


def remove_parallel(out):
    """Buang opsi parallel (permintaan pemilik: layar berkedip bila hidup). Kunci yang tidak ada dibaca 0, jadi
    tumpang tindih game-renderer selalu mati; scene_stream bergantung padanya sehingga ikut dibuang."""
    setup = os.path.join(out, "SOURCE", "PLATFORM", "switch", "switch_setup.c")
    cut(setup, '    { "parallel", 1, PERFORMANCE,', '    { "async_pipeline",')
    exact(setup, '!strncmp(key, "health_regen", 12)) {',
          '!strncmp(key, "health_regen", 12) ||\n                !strcmp(key, "parallel") || !strcmp(key, "paralel") || !strcmp(key, "scene_stream")) {')


def adapt_profiler(out):
    """Sampler PC (config profil_pc) bawaan referensi hanya mengenal nama thread Senran: pakai thread Gundam."""
    setup = os.path.join(out, "SOURCE", "PLATFORM", "switch", "switch_setup.c")
    cut(setup, "static int prof_wanted(const char *name) {", "static void prof_sampler(void *arg) {",
        """static int prof_wanted(const char *name) {
    static const char *const wanted[] = { "utama", "renderer", "MainWorker", "AiThread", "NU::Draw::RequestManager", "CRI Server Manager" };
    for (unsigned i = 0; i < sizeof wanted / sizeof *wanted; i++)
        if (!strcmp(name, wanted[i])) return 1;
    return 0;
}

""")
    exact(setup, "#define PROF_SLOTS 5 ", "#define PROF_SLOTS 6 ")
    exact(setup, "if (R_FAILED(rc)) { prof_failed = (int)rc ? (int)rc : 1; continue; }",
          "if (R_FAILED(rc)) { if ((u32)rc != 0xE401u && (u32)rc != 0xFA01u) prof_failed = (int)rc; continue; }   /* 0xE401/0xFA01: thread selesai / sedang tidak bisa dibaca */")
    exact(setup, 'if (!strcmp(name, "OS_Thread [GpuFunc]") || !strcmp(name, "CThread") || !strcmp(name, "CRI Server Manager")) {',
          'if (!strcmp(name, "utama") || !strcmp(name, "MainWorker") || !strcmp(name, "CRI Server Manager")) {')


def fix_logging(out):
    """debug.log: satu kunci untuk semua penulis, dan LOG_*_ONCE benar-benar sekali."""
    tools = os.path.dirname(os.path.abspath(__file__))
    shutil.copy(os.path.join(tools, "gundam_loglock.c"), os.path.join(out, "SOURCE", "PLATFORM", "switch"))
    exact(os.path.join(out, "TOOLS", "ci", "switch_compile_check.sh"), "-Wl,-z,notext ", "-Wl,-z,notext -Wl,--wrap=_write_r ")
    exact(os.path.join(out, "THIRD_PARTY", "shim", "util", "log.h"), "#define LOG_INFO_ONCE(...) LOG_INFO(__VA_ARGS__)",
          "#define LOG_INFO_ONCE(...) do { static bool senran_once_; if (!senran_once_) { senran_once_ = true; LOG_INFO(__VA_ARGS__); } } while (0)")


def add_gxm_trace(out):
    """Diagnostik sementara: asal panggilan draw (lihat gundam_gxmtrace.c)."""
    tools = os.path.dirname(os.path.abspath(__file__))
    for name in ("gundam_gxmtrace.c", "gundam_modeltrace.c"):
        shutil.copy(os.path.join(tools, name), os.path.join(out, "TOOLS", "recomp", "hle"))
    gxm = os.path.join(out, "THIRD_PARTY", "vita3k", "modules", "SceGxm", "SceGxm.cpp")
    exact(gxm, "static int gxmDrawElementGeneral(",
          "#if defined(SENRAN_PORT) && defined(__SWITCH__)\n"
          "extern \"C\" void gundam_gxm_trace(unsigned, uint32_t);\n"
          "#endif\nstatic int gxmDrawElementGeneral(")
    exact(gxm, "    const void *indices_ptr = indexData.get(emuenv.mem);\n\n    gxmSetUniformBuffers(",
          "    const void *indices_ptr = indexData.get(emuenv.mem);\n"
          "#if defined(SENRAN_PORT) && defined(__SWITCH__)\n"
          "    gundam_gxm_trace(indexCount, indexData.address());\n"
          "#endif\n\n    gxmSetUniformBuffers(")


def add_draw_dump(out):
    """Diagnostik sementara: daftar draw beberapa frame battle (lihat gundam_drawdump.inc)."""
    d = os.path.join(out, "THIRD_PARTY", "vita3k", "renderer", "src", "vulkan")
    shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "gundam_drawdump.inc"), d)
    scene = os.path.join(d, "scene.cpp")
    exact(scene, "#include <cmath>\n\nnamespace renderer::vulkan {\n",
          '#include <cmath>\n#include "gundam_drawdump.inc"\n\nnamespace renderer::vulkan {\n')
    exact(scene, "    // can happen with asynchronous pipeline compilation\n",
          "    gundam_draw_dump(context, type, indices.address(), count, base_vertex, mem);\n\n"
          "    // can happen with asynchronous pipeline compilation\n")


def add_dump_trigger(out):
    """Pemicu perekaman manual: tiap L3+R3 ditekan menaikkan gundam_dump_requests (lihat gundam_drawdump.inc)."""
    inp = os.path.join(out, "SOURCE", "PLATFORM", "switch", "switch_input.c")
    exact(inp, "void switch_input_poll(void) {\n",
          "volatile unsigned gundam_dump_requests;\nextern volatile unsigned gundam_last_frame_draws;\n\nvoid switch_input_poll(void) {\n")
    exact(inp, "    hle_input_state.buttons = b;\n",
          "    hle_input_state.buttons = b;\n"
          "    { static int held; static unsigned long long last; const int now = (b & 0x0006) == 0x0006;\n"
          "      const unsigned long long t = armGetSystemTick() / 19200000ull;   /* detik */\n"
          "      /* otomatis tiap 12 detik saat battle (>120 draw per frame): keadaan badan terekam tanpa menekan tombol */\n"
          "      const int autorec = 0; (void)t; (void)gundam_last_frame_draws;   /* otomatis kini dari renderer ([badan]) */\n"
          "      if ((now && !held) || autorec) { if (gundam_dump_requests < 12) { gundam_dump_requests++; last = t;\n"
          "          fprintf(stderr, \"[rekam] permintaan %u (%s): frame berikutnya dicatat\\n\", gundam_dump_requests, autorec ? \"otomatis\" : \"tombol\"); } }\n"
          "      held = now; }\n")
    exact(inp, "#include <stdint.h>\n", "#include <stdint.h>\n#include <stdio.h>\n")


def add_config_log(out):
    """Log asal config: build, berkas yang dibaca, dan baris mentah surface_sync (untuk menelusuri config yang tidak terbaca)."""
    sw = os.path.join(out, "SOURCE", "PLATFORM", "switch", "switch_setup.c")
    exact(sw, "    FILE *f = fopen(BASE \"/config.ini\", \"r\");\n    if (f) {\n        char line[128], key[64], text[16];\n        while (fgets(line, sizeof line, f)) {\n",
          "    FILE *f = fopen(BASE \"/config.ini\", \"r\");\n    fprintf(stderr, \"[config] build sync-v1; berkas %s/config.ini: %s\\n\", BASE, f ? \"terbuka\" : \"TIDAK ADA\");\n    if (f) {\n        char line[128], key[64], text[16];\n        while (fgets(line, sizeof line, f)) {\n            if (strstr(line, \"surface_sync\") || strstr(line, \"sinkron_surface\")) fprintf(stderr, \"[config] baris mentah: %.60s\", line);\n"
          "            if ((unsigned char)line[0] == 0xEF && (unsigned char)line[1] == 0xBB && (unsigned char)line[2] == 0xBF) memmove(line, line + 3, strlen(line + 3) + 1);   /* BOM editor */\n"
          "            for (char *q = line; *q; q++) { if (*q >= 'A' && *q <= 'Z') *q += 32; else if (*q == ':') *q = '='; else if (*q == '\\\"' || *q == '\\'') *q = ' '; }   /* huruf besar, titik dua, tanda kutip */\n")


def add_surface_sync(out):
    """Surface sync tanpa pemetaan memori/proteksi halaman (config surface_sync=true): tiap scene yang menulis target
    linear disalin dari GPU ke buffer sementara, lalu ke memori game (jalur copy_buffer milik U8U8U8/U4U4U4U4 dipakai untuk semua format)."""
    vk = os.path.join(out, "THIRD_PARTY", "vita3k", "renderer", "src", "vulkan")
    sc = os.path.join(vk, "surface_cache.cpp")
    exact(sc, "    if (!state.features.enable_memory_mapping)\n        return nullptr;\n\n    if (last_written_surface == nullptr",
          "    // Port: jalur tanpa pemetaan memori (staging buffer + salin ke memori game)\n\n    if (last_written_surface == nullptr")
    exact(sc, "    const bool needs_copy_buffer = format_need_additional_memory(last_written_surface->format)\n        || surface_sync_needs_u4u4u4u4_repack(*last_written_surface);",
          "    const bool needs_copy_buffer = true;   // Port: selalu lewat buffer sementara")
    exact(sc, "        *info_added.need_surface_sync = color->surfaceType == SCE_GXM_COLOR_SURFACE_LINEAR;",
          "        *info_added.need_surface_sync = color->surfaceType == SCE_GXM_COLOR_SURFACE_LINEAR && format_support_surface_sync(info_added.format);")
    exact(sc, "    uint8_t *pixels = surface->data.cast<uint8_t>().get(mem);\n",
          """    uint8_t *pixels = surface->data.cast<uint8_t>().get(mem);

    if (!surface_sync_needs_u4u4u4u4_repack(*surface) && !format_need_additional_memory(surface->format) && surface->copy_buffer) {
        // Port: salin hasil GPU ke memori game (tanpa pemetaan memori)
        const size_t row_bytes = static_cast<size_t>(pixel_stride) * vk::blockSize(surface->texture.format);
        const size_t guest_bytes = surface->total_bytes;
        std::memcpy(pixels, surface->copy_buffer->mapped_data, std::min<size_t>(row_bytes * surface->original_height, guest_bytes));
        static unsigned synced;
        if ((++synced % 600) == 1)
            LOG_INFO("[sync] surface {:08x} {}x{} disalin ke memori game (total {})", surface->data.address(), surface->original_width, surface->original_height, synced);
    }
""")
    exact(sc, "    if (last_written_surface == nullptr || !*last_written_surface->need_surface_sync)\n        return nullptr;\n\n    VKContext *context",
          """    {   // diagnostik sementara: kenapa [sync] tidak muncul
        static unsigned calls, nothing, notneeded;
        const unsigned n = ++calls;
        if (last_written_surface == nullptr) ++nothing;
        else if (!*last_written_surface->need_surface_sync) ++notneeded;
        if (n <= 10 || (n % 600) == 0)
            fprintf(stderr, "[sync] panggilan %u: tanpa-target %u, tidak-perlu %u, mprotect=%d\\n", n, nothing, notneeded, (int)can_mprotect_mapped_memory);
    }
    if (last_written_surface == nullptr || !*last_written_surface->need_surface_sync)
        return nullptr;

    VKContext *context""")
    # tanpa pemetaan memori thread penunggu fence tidak ada dan permintaan sync tidak pernah dikirim: aktifkan keduanya
    exact(os.path.join(vk, "creation.cpp"), "    } else {\n        // these are not needed when using memory mapping\n",
          "    } else {\n        if (!state.disable_surface_sync && !state.gpu_request_wait_thread.joinable())\n            state.gpu_request_wait_thread = std::thread(&VKState::wait_thread_function, &state, std::cref(mem));\n        // these are not needed when using memory mapping\n")
    exact(os.path.join(vk, "context.cpp"), "    if (state.features.enable_memory_mapping) {\n        // send it to the wait queue",
          "    if (!state.features.enable_memory_mapping && !state.disable_surface_sync && surface_info && surface_info->need_post_surface_sync) {\n"
          "        state.request_queue.push(FenceWaitRequest{ fence });\n        state.request_queue.push(PostSurfaceSyncRequest{ surface_info });\n    }\n\n"
          "    if (state.features.enable_memory_mapping) {\n        // send it to the wait queue")
    exact(os.path.join(vk, "context.cpp"), "    if (state.features.enable_memory_mapping && !state.disable_surface_sync && submit)",
          "    if (!state.disable_surface_sync && submit)")
    exact(os.path.join(vk, "renderer.cpp"), "    pipeline_cache.init(support_rasterized_order_access);\n",
          "    surface_cache.can_mprotect_mapped_memory = false;   // Port: tanpa proteksi halaman, sinkron semua target linear\n    pipeline_cache.init(support_rasterized_order_access);\n")


def add_surface_log(out):
    """Diagnostik sementara: catat tiap render target warna (alamat, ukuran, format, tiling) dan target yang dipakai sebagai tekstur."""
    sc = os.path.join(out, "THIRD_PARTY", "vita3k", "renderer", "src", "vulkan", "surface_cache.cpp")
    exact(sc, "#include <array>\n", "#include <array>\n#include <set>\n#include <tuple>\n")
    exact(sc, "static void protect_surface(MemState &mem, ColorSurfaceCacheInfo &info) {",
          '''static void gundam_log_surface(const char *what, const ColorSurfaceCacheInfo &i) {
    static std::set<std::tuple<uint32_t, int, int, int, int, int>> seen;
    static int lines;
    const auto key = std::make_tuple(i.data.address(), (int)i.original_width, (int)i.original_height, (int)i.format, (int)i.tiling, what[0] == 's');
    if (lines >= 200 || !seen.insert(key).second) return;
    lines++;
    const char *tn[] = { "swizzled", "tiled", "linear" };
    LOG_INFO("[surf] {} addr={:08x} {}x{} stride={} fmt={} tiling={} sync_fmt={}", what, i.data.address(), i.original_width, i.original_height,
        i.stride_bytes, (int)i.format, (unsigned)i.tiling < 3 ? tn[(int)i.tiling] : "?", format_support_surface_sync(i.format));
}

static void protect_surface(MemState &mem, ColorSurfaceCacheInfo &info) {''')
    exact(sc, "    info_added.tiling = tiling;\n", "    info_added.tiling = tiling;\n    gundam_log_surface(\"target\", info_added);\n")
    exact(sc, "    ColorSurfaceCacheInfo &info = *ite->second;\n\n    const bool expanded_rgba4",
          "    ColorSurfaceCacheInfo &info = *ite->second;\n    gundam_log_surface(\"sampled\", info);\n\n    const bool expanded_rgba4")


def move_shaders(out):
    """Cache shader di sdmc:/switch/Gundam-Switch/shaders (bukan .../cache/shaders)."""
    sw = os.path.join(out, "SOURCE", "PLATFORM", "switch", "switch_setup.c")
    exact(sw, '    setenv("SENRAN_CACHE", BASE "/cache", 1);\n',
          '    setenv("SENRAN_CACHE", BASE "/cache", 1);\n    mkdir(BASE "/shaders", 0777); setenv("SENRAN_SHADERS", BASE "/shaders", 1);\n')
    cpp = os.path.join(out, "SOURCE", "PLATFORM", "vita3k_compat", "src", "compat.cpp")
    exact(cpp, '    g_env->renderer->set_app("PCSE00915", "eboot.bin");   // folder cache/log shader\n',
          '    g_env->renderer->set_app("PCSE00915", "eboot.bin");   // folder cache/log shader\n'
          '    if (const char *sh = std::getenv("SENRAN_SHADERS")) g_env->renderer->shaders_path = fs::path(sh) / "PCSE00915" / "eboot.bin";\n')


def load_shader_cache(out):
    """Panggil pemuat cache shader; kunci cache = hash sumber penerjemah shader setelah semua patch."""
    v = os.path.join(out, "THIRD_PARTY", "vita3k")
    files = []
    for sub in ("shader", "gxm"):
        for d, _, names in os.walk(os.path.join(v, sub)):
            files += [os.path.join(d, n) for n in names]
    files += [os.path.join(v, "renderer", "src", n) for n in ("shaders.cpp", os.path.join("vulkan", "pipeline_cache.cpp"))]
    h = hashlib.sha1()
    for f in sorted(files, key=lambda f: os.path.relpath(f, v)):
        h.update(os.path.relpath(f, v).encode())
        with open(f, "rb") as fh:
            h.update(fh.read())
    compat = os.path.join(out, "SOURCE", "PLATFORM", "vita3k_compat", "src")
    shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "gundam_shadercache.inc"), compat)
    cpp = os.path.join(compat, "compat.cpp")
    exact(cpp, "#include <util/log.h>\n",
          '#include <util/log.h>\n#define GUNDAM_SHADER_KEY "%s"\n#include "gundam_shadercache.inc"\n' % h.hexdigest())
    exact(cpp, "g_env->renderer->late_init(cfg, io.title_id, mem);\n",
          "g_env->renderer->late_init(cfg, io.title_id, mem);\n    gundam_load_shader_cache(*g_env->renderer);\n")


def main(ref, out, link):
    for d in ("TOOLS", "SOURCE", "THIRD_PARTY"):
        shutil.copytree(os.path.join(ref, d), os.path.join(out, d))
    hle = os.path.join(out, "TOOLS", "recomp", "hle")
    patch(os.path.join(hle, "hle_fiber.c"), FIBER)
    patch(os.path.join(hle, "hle_libc_alloc.c"), ALLOC)
    # sceKernelGetFreeMemorySize: Gundam mengalokasikan (sisa - 126 MB) sebagai satu blok, jadi sisa harus
    # kelipatan halaman. Dibatasi 352 MB karena blok CDRAM di runtime ini berbagi heap guest yang sama.
    patch(os.path.join(hle, "hle_kernel.c"),
          {r"uint32_t free_ = GUEST_HEAP_SIZE - g_heap\.used;":
           "uint32_t free_ = (GUEST_HEAP_SIZE - g_heap.used) & ~0xFFFFFu;\n    if (free_ > 0x16000000u) free_ = 0x16000000u;"})
    # _Ctype: referensi tidak memakainya; Gundam mengimpornya. Isi dengan penunjuk tabel milik libc dump.
    patch(os.path.join(hle, "hle_crt.c"),
          {r"ST32\(VAR_SceLibKernel_93B8AA67, 0x5EC0A11Eu\);":
           "ST32(VAR_SceLibKernel_93B8AA67, 0x5EC0A11Eu);\n    ST32(VAR_SceLibc_3CE6109D, LD32(0x80364158u));"})
    sw = os.path.join(out, "SOURCE", "PLATFORM", "switch")
    patch(os.path.join(sw, "switch_setup.c"), {"Senran-Switch": "Gundam-Switch", "PCSE00787": "PCSE00915"})
    compat = os.path.join(out, "SOURCE", "PLATFORM", "vita3k_compat")
    patch(os.path.join(compat, "src", "compat.cpp"), {"PCSE00787": "PCSE00915", "Senran-Switch": "Gundam-Switch"})
    patch(os.path.join(compat, "include", "io", "state.h"), {"PCSE00787": "PCSE00915"})
    patch(os.path.join(out, "TOOLS", "recomp", "main_boot.c"), {"PCSE00787": "PCSE00915"})

    patch(os.path.join(out, "TOOLS", "ci", "switch_compile_check.sh"),
          {"Senran Kagura: Estival Versus": "Mobile Suit Gundam: Extreme VS Force", "SenranEV-Vita": "Gundam-Vita",
           "Senran-Switch": "Gundam-Switch"})
    shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "hle_gundam.c"), hle)
    shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.jpg"), sw)  # ikon NRO 256x256
    tools = os.path.dirname(os.path.abspath(__file__))
    remove_cheats(out)
    remove_parallel(out)
    adapt_profiler(out)
    add_draw_dump(out)
    add_gxm_trace(out)
    add_dump_trigger(out)
    fix_logging(out)
    shutil.copy(os.path.join(tools, "hle_gundam_audiodec.c"), hle)
    # pencatat crash tahan-rusak (menimpa versi referensi) dan penyiapannya
    shutil.copy(os.path.join(tools, "switch_crash.c"), sw)
    patch(os.path.join(sw, "switch_setup.c"),
          {r"    romfsInit\(\);\n": "    romfsInit();\n    { void switch_crash_prepare(void); switch_crash_prepare(); }\n"})
    shutil.copy(os.path.join(tools, "hle_gundam_extra.c"), hle)
    # pendeteksi macet: dump posisi semua thread bila game berhenti mengirim frame
    setup = os.path.join(sw, "switch_setup.c")
    patch(setup, {r"#define MAX_TRACKED 32\n": "#define MAX_TRACKED 96\n"})
    patch(setup, {r"void switch_setup\(void\) \{\n    mkdir": "static void gundam_watch_start(void);\nvoid switch_setup(void) {\n    mkdir"})
    patch(setup, {r"    ram_boost\(\);      ": "    gundam_watch_start();\n    ram_boost();      "})
    with open(os.path.join(tools, "switch_hang.inc"), encoding="utf-8") as inc, open(setup, "a", encoding="utf-8") as f:
        f.write(inc.read())
    cpp = os.path.join(compat, "src", "compat.cpp")
    patch(cpp, {r"static unsigned n;\n(?=        if \(n < 5)": "static unsigned n;\n        gundam_flips = gundam_flips + 1;\n"})
    s = open(cpp, encoding="utf-8").read()
    open(cpp, "w", encoding="utf-8").write('#ifdef __SWITCH__\nextern "C" volatile unsigned gundam_flips;\n#endif\n' + s)
    kernel = os.path.join(hle, "hle_kernel.c")
    # WaitLwCond: daftar sebagai penunggu SEBELUM lwmutex dilepas; kalau tidak, sinyal yang datang di sela itu
    # hilang (di Gundam: semua thread pekerja tidur, thread utama menunggu selamanya).
    exact(kernel, """    pthread_mutex_lock(&mx->m);
    int saved = mx->count;
    mx->owned = 0; mx->count = 0; pthread_cond_broadcast(&mx->cv);
    pthread_mutex_unlock(&mx->m);
    struct timespec dl; int hd = 0, to = 0;
    pthread_mutex_lock(&o->m);
    uint64_t gen = o->signal_gen; o->waiters++;
""", """    struct timespec dl; int hd = 0, to = 0;
    pthread_mutex_lock(&o->m);
    uint64_t gen = o->signal_gen; o->waiters++;
    pthread_mutex_lock(&mx->m);
    int saved = mx->count;
    mx->owned = 0; mx->count = 0; pthread_cond_broadcast(&mx->cv);
    pthread_mutex_unlock(&mx->m);
""")
    # CancelSema(setCount = -1) mengembalikan hitungan ke nilai awal: simpan nilai awalnya.
    exact(kernel, "int sem_max, deleted;", "int sem_max, sem_init, deleted;")
    exact(kernel, "kobj[i].count = (int)c->r[2]; kobj[i].sem_max = (int)c->r[3];",
          "kobj[i].count = kobj[i].sem_init = (int)c->r[2]; kobj[i].sem_max = (int)c->r[3];")
    with open(os.path.join(tools, "hle_gundam_kernel.inc"), encoding="utf-8") as inc, \
         open(os.path.join(hle, "hle_kernel.c"), "a", encoding="utf-8") as f:
        f.write(inc.read())
    with open(os.path.join(tools, "hle_gundam_alloc.inc"), encoding="utf-8") as inc, \
         open(os.path.join(hle, "hle_libc_alloc.c"), "a", encoding="utf-8") as f:
        f.write(inc.read())

    add_surface_log(out)
    add_surface_sync(out)
    add_config_log(out)
    move_shaders(out)
    load_shader_cache(out)

    # Variabel import yang dipakai HLE referensi tetapi tidak diimpor Gundam: beri alamat cadangan.
    have = set(re.findall(r"#define (VAR_\w+)", open(os.path.join(link, "recomp_vars.h")).read()))
    used = set()
    for f in os.listdir(hle):
        used |= set(re.findall(r"\bVAR_Sce\w+_[0-9A-F]{8}\b", open(os.path.join(hle, f), encoding="utf-8").read()))
    with open(os.path.join(link, "recomp_vars.h"), "a") as f:
        for i, v in enumerate(sorted(used - have)):
            f.write("#define %s 0x%08Xu  /* cadangan: tidak diimpor */\n" % (v, 0x8F080000 + i * 0x1000))
    print("runtime disesuaikan; variabel cadangan:", len(used - have))


if __name__ == "__main__":
    main(*sys.argv[1:4])
