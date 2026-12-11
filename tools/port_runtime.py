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


# ============================================================================================================
# LABEL PEMANGKASAN (baca sebelum membuang kode; daftar lengkap: docs/KODE_DILINDUNGI.md)
#   [PROTEKSI: FIX-BUG]      perbaikan bug game/port. Jangan dipangkas.
#   [PROTEKSI: CHEAT]        fungsi cheat yang dipakai pemilik. Jangan dipangkas.
#   [PROTEKSI: CHEAT-RISET]  alat riset cheat (dump memori). Jangan dipangkas tanpa izin pemilik.
#   [BOLEH-DIPANGKAS: ...]   diagnostik/log/build; boleh dibuang bila terbukti boros.
# ============================================================================================================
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
    """[PROTEKSI: FIX-BUG] Buang seluruh menu cheat milik Senran (alamat dan format save-nya tidak berlaku untuk Gundam)."""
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
        """            if (!strcmp(key, "max_zeni") || !strcmp(key, "unlimited_ultimate") ||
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
    """[PROTEKSI: FIX-BUG] Buang opsi parallel (permintaan pemilik: layar berkedip bila hidup). Kunci yang tidak ada dibaca 0, jadi
    tumpang tindih game-renderer selalu mati; scene_stream bergantung padanya sehingga ikut dibuang."""
    setup = os.path.join(out, "SOURCE", "PLATFORM", "switch", "switch_setup.c")
    cut(setup, '    { "parallel", 1, PERFORMANCE,', '    { "async_pipeline",')
    exact(setup, '!strncmp(key, "health_regen", 12)) {',
          '!strncmp(key, "health_regen", 12) ||\n                !strcmp(key, "parallel") || !strcmp(key, "paralel") || !strcmp(key, "scene_stream")) {')


def adapt_profiler(out):
    """[BOLEH-DIPANGKAS: DIAGNOSTIK] Sampler PC (config profil_pc) bawaan referensi hanya mengenal nama thread Senran: pakai thread Gundam."""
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
    """[PROTEKSI: FIX-BUG] Gundam-Switch.log: satu kunci untuk semua penulis, dan LOG_*_ONCE benar-benar sekali."""
    tools = os.path.dirname(os.path.abspath(__file__))
    shutil.copy(os.path.join(tools, "gundam_loglock.c"), os.path.join(out, "SOURCE", "PLATFORM", "switch"))
    exact(os.path.join(out, "TOOLS", "ci", "switch_compile_check.sh"), "-Wl,-z,notext ", "-Wl,-z,notext -Wl,--wrap=_write_r ")
    exact(os.path.join(out, "THIRD_PARTY", "shim", "util", "log.h"), "#define LOG_INFO_ONCE(...) LOG_INFO(__VA_ARGS__)",
          "#define LOG_INFO_ONCE(...) do { static bool senran_once_; if (!senran_once_) { senran_once_ = true; LOG_INFO(__VA_ARGS__); } } while (0)")





def lock_surface_sync(out):
    """[PROTEKSI: FIX-BUG] surface_sync selalu hidup dan tidak lagi ada di config.ini (menyelesaikan badan Mobile Suit hilang acak)."""
    sw = os.path.join(out, "SOURCE", "PLATFORM", "switch", "switch_setup.c")
    exact(sw, '    { "surface_sync", 0, DISPLAY, "true = salin hasil render ke memori game; hanya untuk resolution bulat" },\n', "")
    exact(os.path.join(out, "SOURCE", "PLATFORM", "vita3k_compat", "src", "compat.cpp"),
          'g_env->renderer->disable_surface_sync = !switch_config("surface_sync");', "g_env->renderer->disable_surface_sync = false;   // Gundam: selalu hidup")


def add_config_log(out):
    """[PROTEKSI: FIX-BUG] Pembaca config.ini lebih tangguh: BOM editor, huruf besar, titik dua, dan tanda kutip tidak lagi membuat baris dilewati diam-diam."""
    sw = os.path.join(out, "SOURCE", "PLATFORM", "switch", "switch_setup.c")
    exact(sw, "    FILE *f = fopen(BASE \"/config.ini\", \"r\");\n    if (f) {\n        char line[128], key[64], text[16];\n        while (fgets(line, sizeof line, f)) {\n",
          "    FILE *f = fopen(BASE \"/config.ini\", \"r\");\n    if (f) {\n        char line[128], key[64], text[16];\n        while (fgets(line, sizeof line, f)) {\n\n"
          "            if ((unsigned char)line[0] == 0xEF && (unsigned char)line[1] == 0xBB && (unsigned char)line[2] == 0xBF) memmove(line, line + 3, strlen(line + 3) + 1);   /* BOM editor */\n"
          "            for (char *q = line; *q; q++) { if (*q >= 'A' && *q <= 'Z') *q += 32; else if (*q == ':') *q = '='; else if (*q == '\\\"' || *q == '\\'') *q = ' '; }   /* huruf besar, titik dua, tanda kutip */\n")


def trim_waste(out):
    """[PEMANGKASAN: boleh diperluas] Pemangkasan pemborosan: diagnostik warisan Senran dimatikan, dan penulisan pipeline cache ke SD tidak lagi menahan thread swap."""
    rend = os.path.join(out, "THIRD_PARTY", "vita3k", "renderer", "src")
    # [vk-tex]: 160 baris log + pembacaan memori per sinkronisasi tekstur
    exact(os.path.join(rend, "vulkan", "texture.cpp"), "        if (logged < 160) {", "        if (false && logged < 160) {")
    # [vk-up]: menulis 24 berkas TGA ke SD (lonjakan 848 ms terukur)
    exact(os.path.join(rend, "texture", "cache.cpp"), "    if (count >= 24)\n        return;", "    return;   // Gundam: tanpa dump TGA")
    # pipeline cache: data diambil di thread swap, tetapi berkas ditulis di thread latar (lonjakan 150-170 ms terukur)
    pc = os.path.join(rend, "vulkan", "pipeline_cache.cpp")
    exact(pc, "void PipelineCache::save_pipeline_cache() {", "#include <memory>\n#include <thread>\n#include <vector>\n\nbool senran_async_pipeline_save = false;\n\nvoid PipelineCache::save_pipeline_cache() {")
    exact(pc, """    std::ofstream pipeline_cache_file(path, std::ios::out | std::ios::binary | std::ios::trunc);
    if (!pipeline_cache_file.is_open())
        return;

    LOG_INFO("Saving pipeline cache...");

    // first save the hashes of all pipelines
    auto write_integer = [&]<typename T>(T val) {
        pipeline_cache_file.write(reinterpret_cast<const char *>(&val), sizeof(T));
    };
    write_integer(pipeline_cache_magic);
    write_integer(pipelines.size());
    for (auto &[hash, _] : pipelines) {
        write_integer(hash);
    }

    // then save the cache
    pipeline_cache_file.write(reinterpret_cast<const char *>(pipeline_data.data()), pipeline_data.size());
    pipeline_cache_file.close();
    LOG_INFO("Pipeline cache saved");
""", """    LOG_INFO("Saving pipeline cache...");

    // seluruh isi berkas dirakit di sini (cepat); penulisan ke SD dilakukan di thread latar saat dipanggil dari swap
    std::vector<uint8_t> blob;
    auto write_integer = [&]<typename T>(T val) {
        const uint8_t *b = reinterpret_cast<const uint8_t *>(&val);
        blob.insert(blob.end(), b, b + sizeof(T));
    };
    blob.reserve(pipeline_data.size() + 16 + pipelines.size() * sizeof(uint64_t));
    write_integer(pipeline_cache_magic);
    write_integer(pipelines.size());
    for (auto &[hash, _] : pipelines) {
        write_integer(hash);
    }
    blob.insert(blob.end(), pipeline_data.begin(), pipeline_data.end());

    auto shared_blob = std::make_shared<std::vector<uint8_t>>(std::move(blob));
    auto write_file = [path, shared_blob]() {
        const auto &blob = *shared_blob;
        std::ofstream pipeline_cache_file(path, std::ios::out | std::ios::binary | std::ios::trunc);
        if (!pipeline_cache_file.is_open())
            return;
        pipeline_cache_file.write(reinterpret_cast<const char *>(blob.data()), blob.size());
        pipeline_cache_file.close();
        LOG_INFO("Pipeline cache saved");
    };
    // Gundam: thread latar dicoba dua kali dan keduanya crash di Switch (pelempar system_error tidak dapat ditangkap: unwind tidak tersedia) -> tulis langsung
    write_file();
""")
    rn = os.path.join(rend, "vulkan", "renderer.cpp")
    exact(rn, "void VKState::swap_window() {\n", "extern bool senran_async_pipeline_save;\n\nvoid VKState::swap_window() {\n")
    exact(rn, "        pipeline_cache.save_pipeline_cache();\n\n        pipeline_cache.next_pipeline_cache_save",
          "        senran_async_pipeline_save = true;\n        pipeline_cache.save_pipeline_cache();\n        senran_async_pipeline_save = false;\n\n        pipeline_cache.next_pipeline_cache_save")


def add_surface_sync(out):
    """[PROTEKSI: FIX-BUG] Surface sync tanpa pemetaan memori/proteksi halaman (selalu hidup, bukan pilihan config): tiap scene yang menulis target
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
        if (++synced == 1)
            LOG_INFO("[sync] surface {:08x} {}x{} disalin ke memori game (log sekali)", surface->data.address(), surface->original_width, surface->original_height);
    }
""")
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



def add_m2c_rebase(out):
    """[PROTEKSI: FIX-BUG] Modul m2c_*.elf asli semuanya berbasis 0x81000000. CI memberi tiap modul alamat unik (tools/m2c_rebase.py); pemuat runtime
    menggeser segmen ke alamat itu (seg0_vaddr tabel modul) dan menerapkan relokasi PT_SCE_RELA sendiri, jadi ELF mentah di SD langsung terbaca."""
    rt = os.path.join(out, "TOOLS", "recomp", "rt_host.c")
    exact(rt, "/* memuat ELF modul Vita (dump terdekripsi", r'''static uint32_t gundam_rd(const uint8_t *p) { uint32_t v; memcpy(&v, p, 4); return v; }
static void gundam_reloc(uint32_t code, uint32_t P, uint32_t V, const uint32_t *sv, const uint32_t *sm, int ns) {
    int k = -1;
    for (int i = 0; i < ns; i++) if (sv[i] <= P && P < sv[i] + sm[i]) { k = i; break; }
    if (k < 0 || P - sv[k] >= sm[k] - 3) return;
    uint8_t *m = MEM + P;
    if (code == 2 || code == 38) memcpy(m, &V, 4);
    else if (code == 3) { uint32_t v = V - P; memcpy(m, &v, 4); }
    else if (code == 43 || code == 44) {
        uint32_t v = code == 43 ? (V & 0xFFFF) : ((V >> 16) & 0xFFFF), ins = gundam_rd(m);
        ins = (ins & 0xFFF0F000u) | ((v & 0xF000u) << 4) | (v & 0x0FFFu); memcpy(m, &ins, 4);
    } else if (code == 47 || code == 48) {
        uint32_t v = code == 47 ? (V & 0xFFFF) : ((V >> 16) & 0xFFFF);
        uint16_t hi, lo; memcpy(&hi, m, 2); memcpy(&lo, m + 2, 2);
        hi = (uint16_t)((hi & 0xFBF0u) | (((v >> 11) & 1) << 10) | ((v >> 12) & 0xF));
        lo = (uint16_t)((lo & 0x8F00u) | (((v >> 8) & 7) << 12) | (v & 0xFF));
        memcpy(m, &hi, 2); memcpy(m + 2, &lo, 2);
    }
}
/* relokasi PT_SCE_RELA (format 0 panjang, format 1 pendek) dengan basis segmen yang sudah digeser delta; sama dengan vita_elf_prep.py */
static int gundam_apply_rela(const uint8_t *b, uint32_t phoff, uint16_t phnum, uint32_t delta) {
    uint32_t sv[8], sm[8]; int ns = 0;
    for (int i = 0; i < phnum; i++) {
        uint32_t p[8]; memcpy(p, b + phoff + 32 * i, 32);
        if (p[0] == 1 && ns < 8) { sv[ns] = p[2] + delta; sm[ns] = p[5]; ns++; }
    }
    for (int i = 0; i < phnum; i++) {
        uint32_t p[8]; memcpy(p, b + phoff + 32 * i, 32);
        if (p[0] != 0x60000000u) continue;
        const uint8_t *d = b + p[1]; uint32_t n = p[4], o = 0;
        while (o + 4 <= n) {
            uint32_t w0 = gundam_rd(d + o), fmt = w0 & 0xF, symseg = (w0 >> 4) & 0xF, code = (w0 >> 8) & 0xFF, datseg = (w0 >> 16) & 0xF;
            uint32_t S, P, add, code2 = 0, dist2 = 0;
            if (fmt == 1) {
                if (o + 8 > n) return -1;
                uint32_t w1 = gundam_rd(d + o + 4), off = ((w0 >> 20) & 0xFFF) | ((w1 & 0x3FF) << 12);
                add = w1 >> 10; o += 8;
                S = symseg < (uint32_t)ns ? sv[symseg] : 0; P = datseg < (uint32_t)ns ? sv[datseg] + off : 0xFFFFFFFFu;
            } else if (fmt == 0) {
                if (o + 12 > n) return -1;
                code2 = (w0 >> 20) & 0xFF; dist2 = (w0 >> 28) & 0xF;
                add = gundam_rd(d + o + 4); uint32_t off = gundam_rd(d + o + 8); o += 12;
                S = symseg < (uint32_t)ns ? sv[symseg] : 0; P = datseg < (uint32_t)ns ? sv[datseg] + off : 0xFFFFFFFFu;
            } else return -1;
            gundam_reloc(code, P, S + add, sv, sm, ns);
            if (code2) gundam_reloc(code2, P + dist2 * 2, S + add, sv, sm, ns);
        }
    }
    return 0;
}

/* memuat ELF modul Vita (dump terdekripsi''')
    exact(rt, "    int first = 1;\n    if (phnum) {\n", "    int first = 1; uint32_t rebase_delta = 0;\n    if (phnum) {\n")
    exact(rt, r'''            if (first && expect_vaddr && p[2] != expect_vaddr) {
                fprintf(stderr, "%s: vaddr segmen 0x%08X, diharapkan 0x%08X (file modul lain?)\n", path, p[2], expect_vaddr);
                free(b); return -1;
            }
            first = 0;
            memcpy(MEM + p[2], b + p[1], p[4]);
            memset(MEM + p[2] + p[4], 0, p[5] - p[4]);
''', r'''            if (first && expect_vaddr && p[2] != expect_vaddr) {
                int has_rela = 0;
                for (int j = 0; j < phnum; j++) { uint32_t t; memcpy(&t, b + phoff + 32 * j, 4); if (t == 0x60000000u) has_rela = 1; }
                if (!has_rela) {
                    fprintf(stderr, "%s: vaddr segmen 0x%08X, diharapkan 0x%08X (file modul lain?)\n", path, p[2], expect_vaddr);
                    free(b); return -1;
                }
                rebase_delta = expect_vaddr - p[2];   /* ELF mentah (belum relokasi): geser ke alamat unik lalu relokasi */
            }
            first = 0;
            memcpy(MEM + (uint32_t)(p[2] + rebase_delta), b + p[1], p[4]);
            memset(MEM + (uint32_t)(p[2] + rebase_delta) + p[4], 0, p[5] - p[4]);
''')
    exact(rt, "    free(b);\n    return 0;\n}\nint rt_load_image(",
          '    if (rebase_delta && gundam_apply_rela(b, phoff, phnum, rebase_delta)) { fprintf(stderr, "%s: relokasi gagal\\n", path); free(b); return -1; }\n    free(b);\n    return 0;\n}\nint rt_load_image(')


def add_obj_cache(out):
    """[BOLEH-DIPANGKAS: BUILD] Cache objek hasil kompilasi (aktif hanya bila CC_CACHE di-set): kunci = hash keluaran preprocessor + flag, jadi berkas yang
    tidak berubah tidak dikompilasi ulang walau waktu berkasnya baru; entri yang tidak terpakai pada build ini dibuang."""
    sh = os.path.join(out, "TOOLS", "ci", "switch_compile_check.sh")
    exact(sh, 'export B INC ARCH\n', 'export B INC ARCH\nif [ -n "${CC_CACHE:-}" ]; then mkdir -p "$CC_CACHE"; export CC_CACHE; touch "$B/.stamp"; sleep 1; fi\n[ -n "${CC_BUDGET:-}" ] && export CC_DEADLINE=$(( $(date +%s) + CC_BUDGET ))\n: > "$B/skipped.txt"\n')
    exact(sh, """  if $cc $opt -fno-strict-aliasing -fwrapv -w -fmax-errors=8 $ARCH $INC -c {} -o "$B/obj/$n.o" 2> "$B/err/$n.log"; then rm "$B/err/$n.log"; fi'""",
          """  fl="$opt -fno-strict-aliasing -fwrapv -w -fmax-errors=8 $ARCH"
  h=""
  if [ -n "${CC_CACHE:-}" ]; then
    h=$( { echo "$cc $fl"; $cc $fl $INC -E {} 2>/dev/null; } | sha256sum | cut -c1-40 )
    if [ -f "$CC_CACHE/$h.o" ]; then cp "$CC_CACHE/$h.o" "$B/obj/$n.o"; touch "$CC_CACHE/$h.o"; rm -f "$B/err/$n.log"; exit 0; fi
  fi
  if [ -n "${CC_DEADLINE:-}" ] && [ "$(date +%s)" -gt "$CC_DEADLINE" ]; then echo {} >> "$B/skipped.txt"; rm -f "$B/err/$n.log"; exit 0; fi
  if $cc $fl $INC -c {} -o "$B/obj/$n.o" 2> "$B/err/$n.log"; then
    rm "$B/err/$n.log"
    if [ -n "$h" ]; then cp "$B/obj/$n.o" "$CC_CACHE/$h.o"; fi
  fi'
if [ -n "${CC_CACHE:-}" ]; then
  find "$CC_CACHE" -name '*.o' ! -newer "$B/.stamp" -delete
  echo "cache objek: $(ls "$CC_CACHE" | wc -l) berkas, $(du -sh "$CC_CACHE" | cut -f1)" >> "$B/report.txt"
fi
if [ -s "$B/skipped.txt" ]; then
  echo "BELUM SELESAI: $(wc -l < "$B/skipped.txt") berkas belum dikompilasi (batas waktu). Cache disimpan; jalankan workflow lagi untuk melanjutkan." | tee -a "$B/report.txt"
  exit 2
fi""")


def add_state_perf(out):
    """[BOLEH-DIPANGKAS: DIAGNOSTIK] Diagnostik performa: waktu thread renderer per jenis SetState (program, texture, uniform_buffer, ...), dilaporkan tiap 20 detik
    sebagai "[perf-state] ..." bila perf_report aktif. Hanya mengukur; tidak mengubah perilaku."""
    f = os.path.join(out, "THIRD_PARTY", "vita3k", "renderer", "src", "state_set.cpp")
    exact(f, "#include <config/state.h>\n", r"""#include <config/state.h>
#include <chrono>
#include <cstdio>
extern "C" int switch_config(const char *key);   // switch_setup.c
""")
    exact(f, "        result->second(renderer, mem, config, helper, render_context);\n", r"""#ifdef SENRAN_PORT
        static const bool perf_on = switch_config("perf_report") != 0;
        if (perf_on) {
            static const char *const names[] = { "region_clip", "program", "viewport", "depth_bias", "depth_func", "depth_write", "polygon_mode", "line_width",
                "stencil_func", "texture", "stencil_ref", "vertex_stream", "two_sided", "cull_mode", "uniform_buffer", "fragment_enable", "visibility_buffer", "visibility_index" };
            static uint64_t ns[24], cnt[24];
            static std::chrono::steady_clock::time_point win = std::chrono::steady_clock::now();
            const auto t0 = std::chrono::steady_clock::now();
            result->second(renderer, mem, config, helper, render_context);
            const auto t1 = std::chrono::steady_clock::now();
            const unsigned k = static_cast<unsigned>(gxm_state_to_set);
            if (k < 24) { ns[k] += std::chrono::duration_cast<std::chrono::nanoseconds>(t1 - t0).count(); cnt[k]++; }
            if (t1 - win > std::chrono::seconds(20)) {
                const double sec = std::chrono::duration<double>(t1 - win).count();
                char line[1000]; int n = std::snprintf(line, sizeof line, "[perf-state] per detik (ms, jumlah):");
                for (unsigned i = 0; i < 18 && n < 560; i++) {
                    if (cnt[i]) n += std::snprintf(line + n, sizeof line - n, " %s=%.0f/%.0f", names[i], ns[i] / 1e6 / sec, cnt[i] / sec);
                    ns[i] = cnt[i] = 0;
                }
                std::fprintf(stderr, "%s\n", line);
                win = t1;
            }
        } else
#endif
        result->second(renderer, mem, config, helper, render_context);
""")


def add_hash_lazy(out):
    """[PEMANGKASAN: boleh diperluas] Hash tekstur (XXH3, ~seluruh beban SetState di log battle: texture=200-230 ms/detik) dihitung ulang
    tiap "generasi"; generasi dinaikkan oleh hampir semua perintah selain draw/state. Dengan texture_hash_hemat, perintah yang pasti tidak
    menulis memori guest (SetContext, MidSceneFlush, Nop, Signal*, NewFrame, SetScreenFilter, Create/Destroy*) tidak lagi menaikkan generasi.
    WaitSyncObject, SyncSurfaceData, Transfer*, MemoryMap/Unmap tetap menaikkan. Hitungan dilaporkan di [perf-state]."""
    rend = os.path.join(out, "THIRD_PARTY", "vita3k", "renderer", "src")
    b = os.path.join(rend, "batch.cpp")
    exact(b, 'extern "C" int switch_config(const char *key);   // switch_setup.c\n',
          'extern "C" int switch_config(const char *key);   // switch_setup.c\n'
          'extern "C" { unsigned long long senran_inval_run = 0, senran_inval_skip = 0; }   // dilaporkan di [perf-state] (state_set.cpp)\n')
    exact(b, "    default: return 6;\n    }\n}\n#endif\n", r"""    default: return 6;
    }
}
// true = perintah ini pasti tidak menulis memori guest, jadi hash tekstur yang sudah dihitung tetap berlaku
static bool senran_keep_hashes(CommandOpcode opcode) {
    static const bool lazy = switch_config("texture_hash_hemat") != 0;
    if (!lazy) return false;
    switch (opcode) {
    case CommandOpcode::SetContext:
    case CommandOpcode::MidSceneFlush:
    case CommandOpcode::Nop:
    case CommandOpcode::SignalSyncObject:
    case CommandOpcode::SignalNotification:
    case CommandOpcode::NewFrame:
    case CommandOpcode::SetScreenFilter:
    case CommandOpcode::CreateContext:
    case CommandOpcode::CreateRenderTarget:
    case CommandOpcode::DestroyRenderTarget:
    case CommandOpcode::DestroyContext: return true;
    default: return false;
    }
}
#endif
""")
    exact(b, """        if (cmd->opcode != CommandOpcode::Draw && cmd->opcode != CommandOpcode::SetState)
            state.get_texture_cache()->invalidate_hashes();
""", r"""        if (cmd->opcode != CommandOpcode::Draw && cmd->opcode != CommandOpcode::SetState) {
#if defined(SENRAN_PORT) && defined(__SWITCH__)
            if (senran_keep_hashes(cmd->opcode)) {
                senran_inval_skip++;
            } else {
                senran_inval_run++;
                state.get_texture_cache()->invalidate_hashes();
            }
#else
            state.get_texture_cache()->invalidate_hashes();
#endif
        }
""")
    sw = os.path.join(out, "SOURCE", "PLATFORM", "switch", "switch_setup.c")
    exact(sw, '    { "perf_report", 1, PERFORMANCE,',
          '    { "texture_hash_hemat", 1, PERFORMANCE, "Vulkan: hash tekstur tidak dihitung ulang setelah perintah yang pasti tidak menulis memori guest (SetContext dll); false = perilaku Vita3K asli bila ada tekstur basi/glitch" },\n'
          '    { "perf_report", 1, PERFORMANCE,')
    f = os.path.join(rend, "state_set.cpp")
    exact(f, 'extern "C" int switch_config(const char *key);   // switch_setup.c\n',
          'extern "C" int switch_config(const char *key);   // switch_setup.c\nextern "C" unsigned long long senran_inval_run, senran_inval_skip;   // batch.cpp\n')
    exact(f, '                std::fprintf(stderr, "%s\\n", line);\n',
          '                n += std::snprintf(line + n, sizeof line - n, " | invalidasi-hash: jalan=%.0f lewat=%.0f per detik", senran_inval_run / sec, senran_inval_skip / sec);\n'
          '                senran_inval_run = senran_inval_skip = 0;\n'
          '                std::fprintf(stderr, "%s\\n", line);\n')


def add_unlock_cheat(out):
    """[PROTEKSI: CHEAT] (unlock_everything, max_unit_level, unlimited_gp, parser config numerik) Cheat buka-kunci di memori (config: unlock_everything): isi data0000.bin dipatch sesudah dibaca ke memori game."""
    tools = os.path.dirname(os.path.abspath(__file__))
    io = os.path.join(out, "TOOLS", "recomp", "hle", "hle_io.c")
    exact(io, "#define MAX_FD 256\nstatic int fds[MAX_FD];\n",
          "#define MAX_FD 256\nstatic int fds[MAX_FD];\nstatic unsigned char savefd[MAX_FD];   /* 1 = fd data0000.bin di savedata0 */\nvoid gundam_cheat_apply(uint8_t *buf, uint64_t off, size_t n);\n")
    exact(io, "    for (int i = 1; i < MAX_FD; i++) if (!fds[i]) { fds[i] = fd + 1; c->r[0] = 0x10000u + (uint32_t)i; return; }",
          "    for (int i = 1; i < MAX_FD; i++) if (!fds[i]) {\n        fds[i] = fd + 1; c->r[0] = 0x10000u + (uint32_t)i;\n"
          "        savefd[i] = (strstr(p, \"data0000.bin\") != NULL && !(conv_flags(c->r[1]) & (O_WRONLY | O_CREAT | O_TRUNC))); return; }")
    exact(io, "close(fd); fds[c->r[0] - 0x10000u] = 0; c->r[0] = 0; }", "close(fd); savefd[c->r[0] - 0x10000u] = 0; fds[c->r[0] - 0x10000u] = 0; c->r[0] = 0; }")
    exact(io, "    ssize_t n = guest_read(fd, MEM + c->r[1], c->r[2], -1); c->r[0] = n < 0 ? sce_errno(errno) : (uint32_t)n;\n",
          "    uint32_t gi = c->r[0] - 0x10000u; off_t cur = savefd[gi] ? lseek(fd, 0, SEEK_CUR) : 0;\n"
          "    ssize_t n = guest_read(fd, MEM + c->r[1], c->r[2], -1);\n"
          "    if (n > 0 && savefd[gi]) gundam_cheat_apply(MEM + c->r[1], (uint64_t)cur, (size_t)n);\n"
          "    c->r[0] = n < 0 ? sce_errno(errno) : (uint32_t)n;\n")
    exact(io, "    ssize_t n = guest_read(fd, MEM + c->r[1], c->r[2], (long long)off); c->r[0] = n < 0 ? sce_errno(errno) : (uint32_t)n;\n",
          "    ssize_t n = guest_read(fd, MEM + c->r[1], c->r[2], (long long)off);\n"
          "    if (n > 0 && savefd[c->r[0] - 0x10000u]) gundam_cheat_apply(MEM + c->r[1], off, (size_t)n);\n"
          "    c->r[0] = n < 0 ? sce_errno(errno) : (uint32_t)n;\n")
    with open(os.path.join(tools, "hle_gundam_cheat.inc"), encoding="utf-8") as inc, open(io, "a", encoding="utf-8") as f:
        f.write(inc.read())
    screen = os.path.join(out, "THIRD_PARTY", "vita3k", "renderer", "src", "vulkan", "screen_renderer.cpp")   # boost tanpa batas: dipanggil tiap frame
    exact(screen, "void ScreenRenderer::swap_window() {\n", 'extern "C" void switch_boost_tick(void);   // hle_io.c\n\nvoid ScreenRenderer::swap_window() {\n')
    exact(screen, "    senran_perf::swap_tick();\n", "    senran_perf::swap_tick();\n    switch_boost_tick();\n")
    sw = os.path.join(out, "SOURCE", "PLATFORM", "switch", "switch_setup.c")
    exact(sw, "enum { DISPLAY, PERFORMANCE, DIAGNOSTICS, GROUP_COUNT };", "enum { DISPLAY, PERFORMANCE, CHEAT, DIAGNOSTICS, GROUP_COUNT };")
    exact(sw, '"PERFORMANCE", "DIAGNOSTICS (biarkan false saat bermain biasa)"', '"PERFORMANCE", "CHEAT (hanya di memori; berkas save tidak berubah sampai kamu menyimpan game)", "DIAGNOSTICS (biarkan false saat bermain biasa)"')
    exact(sw, '    { "profil_pc", 0, DIAGNOSTICS,',
          '    { "unlock_everything", 0, CHEAT, "true = semua stage clear + bintang penuh (255 misi) dan semua Gundam di data master terbuka, seperti save lengkap (hanya di memori)" },\n'
          '    { "unlimited_gp", 0, CHEAT, "false = mati; angka (mis. 500000) = GP dijaga tetap sebesar angka itu (maks 999999999; hanya di memori sampai game disimpan)" },\n'
          '    { "max_unit_level", 0, CHEAT, "true = EXP semua Gundam 1000 (level MAX): seluruh link skill level 2..MAX ikut terbuka (hanya di memori sampai game disimpan)" },\n'
          '    { "unlimited_boost", 0, CHEAT, "true = gauge boost pemain selalu penuh (struct dicari di heap tiap 2 detik; hanya di memori)" },\n'
          '    { "profil_pc", 0, DIAGNOSTICS,')

    exact(sw, "static void write_config(void) {\n", r"""/* kunci numerik: false = mati, angka = jumlahnya (maks 999999999) */
static int cfg_numeric(const char *key) { return !strcmp(key, "unlimited_gp"); }
static int parse_cfg(const char *key, const char *text) {
    if (!cfg_numeric(key)) return parse_bool(text);
    if (!strcasecmp(text, "false") || !strcasecmp(text, "off")) return 0;
    if (!strcasecmp(text, "true") || !strcasecmp(text, "on")) return 999999999;
    size_t n = strlen(text);
    if (n == 0 || strspn(text, "0123456789") != n) return -1;
    if (n > 9) return 999999999;
    return atoi(text);
}
static const char *cfg_text(unsigned i, char *buf, size_t sz) {
    if (cfg_numeric(config[i].key) && config[i].value > 0) { snprintf(buf, sz, "%d", config[i].value); return buf; }
    return config[i].value ? "true" : "false";
}

static void write_config(void) {
""")
    exact(sw, 'if (config[i].group == group) fprintf(f, "# %s\\n%s=%s\\n", config[i].note, config[i].key, config[i].value ? "true" : "false");',
          'if (config[i].group == group) { char nb[16]; fprintf(f, "# %s\\n%s=%s\\n", config[i].note, config[i].key, cfg_text(i, nb, sizeof nb)); }')
    exact(sw, "const int value = parse_bool(text);", "const int value = parse_cfg(config[i].key, text);")
    exact(sw, 'if (!strcmp(text, "0") || !strcmp(text, "1")) old_format = 1;', 'if ((!strcmp(text, "0") || !strcmp(text, "1")) && !cfg_numeric(key)) old_format = 1;')
    exact(sw, 'fprintf(stderr, "[config] %s=%s\\n", config[i].key, config[i].value ? "true" : "false");',
          '{ char nb[16]; fprintf(stderr, "[config] %s=%s\\n", config[i].key, cfg_text(i, nb, sizeof nb)); }')


def add_input_log(out):
    """[BOLEH-DIPANGKAS: DIAGNOSTIK] Catat (maks 30 kali) saat tombol L/R/ZL/ZR berubah, supaya terlihat apakah tombol sampai ke lapisan input."""
    f = os.path.join(out, "SOURCE", "PLATFORM", "switch", "switch_input.c")
    exact(f, "#include <stdint.h>\n", "#include <stdint.h>\n#include <stdio.h>\n")
    exact(f, "    hle_input_state.buttons = b;\n",
          "    { static uint32_t lb; static int n; const uint32_t m = b & 0x300;\n"
          "      if (m != lb && n < 30) { n++; fprintf(stderr, \"[input] L/R: nx=%llx (L=%d ZL=%d R=%d ZR=%d) -> vita=%03x\\n\", (unsigned long long)held,\n"
          "          !!(held & HidNpadButton_L), !!(held & HidNpadButton_ZL), !!(held & HidNpadButton_R), !!(held & HidNpadButton_ZR), m); }\n"
          "      lb = m; }\n    hle_input_state.buttons = b;\n")


def add_save_log(out):
    """[BOLEH-DIPANGKAS: DIAGNOSTIK] Catat tiap panggilan sceAppUtilSaveDataDataSave/DataRemove ke log (diagnosis autosave yang tidak tersimpan di game versi update)."""
    f = os.path.join(out, "TOOLS", "recomp", "hle", "hle_appdlg.c")
    exact(f, "    uint32_t slot = c->r[0], files = c->r[1], num = c->r[2], req = STACK_ARG(c, 0);\n",
          "    uint32_t slot = c->r[0], files = c->r[1], num = c->r[2], req = STACK_ARG(c, 0);\n"
          "    fprintf(stderr, \"[save] DataSave slot=%u num=%u\\n\", slot ? LD32(slot) : 0xFFFFFFFFu, num);\n"
          "    { void gundam_pool_tag(const char *); gundam_pool_tag(\"DataSave mulai\"); }\n")
    exact(f, "        if (!slot_write(id, sp)) RET(APPUTIL_ERR_NO_SPACE);\n    }\n    RET(0);\n}\nvoid hlen_sceAppUtilSaveDataDataRemove",
          "        if (!slot_write(id, sp)) RET(APPUTIL_ERR_NO_SPACE);\n    }\n    { void gundam_pool_tag(const char *); gundam_pool_tag(\"DataSave selesai\"); }\n    RET(0);\n}\nvoid hlen_sceAppUtilSaveDataDataRemove")
    exact(f, "        char p[1024]; if (!LD32(it) || !save_path(GSTR(LD32(it)), p, sizeof p)) RET(APPUTIL_ERR_PARAM);\n        make_parents(p);\n",
          "        char p[1024]; if (!LD32(it) || !save_path(GSTR(LD32(it)), p, sizeof p)) { fprintf(stderr, \"[save] jalur ditolak: %s\\n\", LD32(it) ? GSTR(LD32(it)) : \"(null)\"); RET(APPUTIL_ERR_PARAM); }\n"
          "        fprintf(stderr, \"[save] item %u: %s ukuran=%u offset=%llu mode=%u\\n\", i, p, size, (unsigned long long)off, mode);\n        make_parents(p);\n")
    # Di Switch (FAT) membuka data0000.bin untuk tulis gagal (errno 5) selama masih ada fd baca ke berkas yang sama; versi update menyimpan
    # sementara fd baca itu masih terbuka. Gagal buka -> lepas fd baca savedata milik HLE lalu coba lagi satu kali.
    exact(f, "        int fd = open(p, O_WRONLY | O_CREAT, 0666); if (fd < 0) RET(APPUTIL_ERR_NO_SPACE);\n",
          "        int gundam_release_save_fds(void);\n"
          "        int fd = open(p, O_WRONLY | O_CREAT, 0666);\n"
          "        if (fd < 0) { int e0 = errno, nrel = gundam_release_save_fds(); fprintf(stderr, \"[save] buka %s gagal (errno %d), lepas %d fd baca savedata lalu ulang\\n\", p, e0, nrel); if (nrel) fd = open(p, O_WRONLY | O_CREAT, 0666); }\n"
          "        if (fd < 0) { fprintf(stderr, \"[save] gagal buka %s (errno %d)\\n\", p, errno); RET(APPUTIL_ERR_NO_SPACE); }\n")
    exact(f, "        if (close(fd) || bad) RET(APPUTIL_ERR_NO_SPACE);\n",
          "        if (close(fd) || bad) { fprintf(stderr, \"[save] gagal tulis %s (errno %d)\\n\", p, errno); RET(APPUTIL_ERR_NO_SPACE); }\n")


def add_mem_report(out):
    """[BOLEH-DIPANGKAS: DIAGNOSTIK] Baris [mem] di laporan [cpu] (tiap 600 frame): heap malloc yang benar-benar dipakai, bukan angka pesanan heap libnx."""
    sw = os.path.join(out, "SOURCE", "PLATFORM", "switch", "switch_setup.c")
    exact(sw, "#include <reent.h>\n", "#include <reent.h>\n#include <malloc.h>\n")
    exact(sw, '    fprintf(stderr, "[cpu]%s\\n", !readable ? " tidak terbaca" : length ? text : " semua di bawah 3%");\n',
          '    fprintf(stderr, "[cpu]%s\\n", !readable ? " tidak terbaca" : length ? text : " semua di bawah 3%");\n'
          '    {\n        struct mallinfo mi = mallinfo();\n        u64 total = 0, used = 0;\n'
          '        svcGetInfo(&total, InfoType_TotalMemorySize, CUR_PROCESS_HANDLE, 0);\n        svcGetInfo(&used, InfoType_UsedMemorySize, CUR_PROCESS_HANDLE, 0);\n'
          '        fprintf(stderr, "[mem] malloc dipakai %u MB, heap malloc %u MB, bebas di heap malloc %u MB | proses terpesan %llu dari %llu MB\\n",\n'
          '                (unsigned)((unsigned)mi.uordblks >> 20), (unsigned)((unsigned)mi.arena >> 20), (unsigned)((unsigned)mi.fordblks >> 20),\n'
          '                (unsigned long long)(used >> 20), (unsigned long long)(total >> 20));\n    }\n')


def add_mem_dump(out):
    """[PROTEKSI: CHEAT-RISET] Dump memori game (config dump_memori, L3 + R3) untuk riset cheat bar/angka; analisis offline dengan tools/memdiff.py."""
    tools = os.path.dirname(os.path.abspath(__file__))
    sw = os.path.join(out, "SOURCE", "PLATFORM", "switch")
    with open(os.path.join(tools, "hle_gundam_memdump.inc"), encoding="utf-8") as inc, open(os.path.join(sw, "switch_input.c"), "a", encoding="utf-8") as f:
        f.write(inc.read())
    setup = os.path.join(sw, "switch_setup.c")
    exact(setup, '    { "profil_pc", 0, DIAGNOSTICS,',
          '    { "dump_memori", 0, CHEAT, "true = L3 + R3 menyimpan memori game ke cache/dump_memori/NN/ (riset cheat bar/angka; layar berhenti beberapa detik)" },\n'
          '    { "profil_pc", 0, DIAGNOSTICS,')
    screen = os.path.join(out, "THIRD_PARTY", "vita3k", "renderer", "src", "vulkan", "screen_renderer.cpp")
    exact(screen, "void ScreenRenderer::swap_window() {\n",
          'extern "C" int switch_config(const char *key);        // switch_setup.c\nextern "C" int switch_dump_combo(void);               // switch_input.c\n'
          'extern "C" void switch_memdump(unsigned frame_no);    // switch_input.c\n\nvoid ScreenRenderer::swap_window() {\n')
    exact(screen, "    senran_perf::swap_tick();\n",
          "    senran_perf::swap_tick();\n    {   // dump_memori (bawaan false): L3 + R3 menulis memori game ke cache/dump_memori/NN/\n"
          "        static const bool dump_on = switch_config(\"dump_memori\") != 0;\n        static bool held;\n        static unsigned frame_no;\n"
          "        frame_no++;\n        if (dump_on) {\n            const bool combo = switch_dump_combo() != 0;\n"
          "            if (combo && !held) switch_memdump(frame_no);\n            held = combo;\n        }\n    }\n")


def move_shaders(out):
    """[PROTEKSI: FIX-BUG] Cache shader di sdmc:/switch/Gundam-Switch/shaders (bukan .../cache/shaders)."""
    sw = os.path.join(out, "SOURCE", "PLATFORM", "switch", "switch_setup.c")
    exact(sw, '    setenv("SENRAN_CACHE", BASE "/cache", 1);\n',
          '    setenv("SENRAN_CACHE", BASE "/cache", 1);\n    mkdir(BASE "/shaders", 0777); setenv("SENRAN_SHADERS", BASE "/shaders", 1);\n')
    cpp = os.path.join(out, "SOURCE", "PLATFORM", "vita3k_compat", "src", "compat.cpp")
    exact(cpp, '    g_env->renderer->set_app("PCSE00915", "eboot.bin");   // folder cache/log shader\n',
          '    g_env->renderer->set_app("PCSE00915", "eboot.bin");   // folder cache/log shader\n'
          '    if (const char *sh = std::getenv("SENRAN_SHADERS")) g_env->renderer->shaders_path = fs::path(sh) / "PCSE00915" / "eboot.bin";\n')


def load_shader_cache(out):
    """[PROTEKSI: FIX-BUG] Panggil pemuat cache shader; kunci cache = hash sumber penerjemah shader setelah semua patch."""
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
    patch(os.path.join(sw, "switch_setup.c"), {"Senran-Switch": "Gundam-Switch", "PCSE00787": "PCSE00915", "/debug.log": "/Gundam-Switch.log"})
    compat = os.path.join(out, "SOURCE", "PLATFORM", "vita3k_compat")
    patch(os.path.join(compat, "src", "compat.cpp"), {"PCSE00787": "PCSE00915", "Senran-Switch": "Gundam-Switch"})
    patch(os.path.join(compat, "include", "io", "state.h"), {"PCSE00787": "PCSE00915"})
    patch(os.path.join(out, "TOOLS", "recomp", "main_boot.c"), {"PCSE00787": "PCSE00915"})
    # semua ELF (eboot, lib, modul m2c_*) dibaca HANYA dari <aset game>/elf/ dengan struktur folder yang sama dengan game/dump:
    #   elf/eboot.elf, elf/sce_module/<lib>.elf, elf/40msc/prx/release/<grup>/m2c_mot_*.elf,
    #   elf/50ai/unit/prx/release/<grup>/m2c_ai_*.elf, elf/50ai/rts/prx/release/<bab>/m2c_rts_ai_*.elf. Tidak ada jalur cadangan.
    mb = os.path.join(out, "TOOLS", "recomp", "main_boot.c")
    exact(mb, "int main(int argc, char **argv) {\n",
          '''#include <string.h>
static void gundam_elf_path(char *p, size_t n, const char *vd, const char *img) {
    if (!strncmp(img, "m2c_rts_ai_", 11)) snprintf(p, n, "%s/elf/50ai/rts/prx/release/%.2s/%s", vd, img + 11, img);
    else if (!strncmp(img, "m2c_ai_", 7) || !strncmp(img, "m2c_mot_", 8)) {
        const int ai = img[4] == 'a';
        const char *g = img + (ai ? 7 : 8), *e = strchr(g, '_');
        snprintf(p, n, "%s/elf/%s/prx/release/%.*s/%s", vd, ai ? "50ai/unit" : "40msc", e ? (int)(e - g) : 0, g, img);
    } else if (!strcmp(img, "eboot.elf")) snprintf(p, n, "%s/elf/eboot.elf", vd);
    else snprintf(p, n, "%s/elf/sce_module/%s", vd, img);
}

int main(int argc, char **argv) {
''')
    exact(mb, '        char p[1024]; snprintf(p, sizeof p, "%s/%s", vd, recomp_modules[i].image);\n',
          '        char p[1024]; gundam_elf_path(p, sizeof p, vd, recomp_modules[i].image);\n')
    # pencatatan waktu startup (ms sejak main) supaya bagian yang lambat terlihat di log
    exact(mb, "#include <string.h>\nstatic void gundam_elf_path",
          "#include <string.h>\n#include <time.h>\nstatic long gundam_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (long)(t.tv_sec * 1000 + t.tv_nsec / 1000000); }\nstatic long gundam_t0;\nlong gundam_boot_ms(void) { return gundam_t0 ? gundam_ms() - gundam_t0 : 0; }\nstatic void gundam_elf_path")
    exact(mb, "    for (unsigned i = 0; i < recomp_module_count; i++) {\n        char p[1024]; gundam_elf_path",
          "    const long t_awal = gundam_ms();\n    gundam_t0 = t_awal;\n    for (unsigned i = 0; i < recomp_module_count; i++) {\n        char p[1024]; gundam_elf_path")
    exact(mb, "        if (rt_load_image_checked(p, recomp_modules[i].seg0_vaddr))",
          "        const long t_img = gundam_ms();\n        const int gagal_img = rt_load_image_checked(p, recomp_modules[i].seg0_vaddr);\n"
          "        { const long d = gundam_ms() - t_img; if (i == 0) fprintf(stderr, \"[waktu] image pertama %s: %ld ms (termasuk alokasi+nol 896 MB memori guest)\\n\", recomp_modules[i].image, d);\n"
          "          else if (d >= 40) fprintf(stderr, \"[waktu] image lambat %s: %ld ms\\n\", recomp_modules[i].image, d); }\n        if (gagal_img)")
    exact(mb, "    hle_init_vars();\n",
          "    fprintf(stderr, \"[waktu] muat %u image ELF: %ld ms\\n\", recomp_module_count, gundam_ms() - t_awal);\n    hle_init_vars();\n")
    exact(mb, "    static CPU c;\n",
          "    fprintf(stderr, \"[waktu] init GXM selesai: %ld ms sejak main\\n\", gundam_ms() - t_awal);\n    static CPU c;\n")
    exact(mb, "        recomp_modules[i].start(&c);\n",
          "        const long t_mod = gundam_ms();\n        recomp_modules[i].start(&c);\n        if (gundam_ms() - t_mod >= 200 || !strcmp(recomp_modules[i].name, \"eboot\")) fprintf(stderr, \"[waktu] module_start %s: %ld ms (total %ld ms)\\n\", recomp_modules[i].name, gundam_ms() - t_mod, gundam_ms() - t_awal);\n")

    # [PEMANGKASAN] log boot: 281 modul x 2 baris ditulis satu per satu ke SD tanpa buffer di thread utama (profil: fsFileWrite = 7,8% sampel utama
    # selama 30 detik pertama). Baris sukses dibuang; hanya modul gagal, modul lambat (>= 200 ms) dan awal eboot yang dicatat.
    exact(mb, r"""        fprintf(stderr, "[boot] module_start %s\n", recomp_modules[i].name);
""", r"""        if (!strcmp(recomp_modules[i].name, "eboot")) fprintf(stderr, "[boot] module_start eboot (game mulai: %ld ms sejak main)\n", gundam_ms() - t_awal);
""")
    exact(mb, r"""        fprintf(stderr, "[boot] module_start %s -> %08X\n", recomp_modules[i].name, c.r[0]);
""", r"""        if (c.r[0] != 0) fprintf(stderr, "[boot] module_start %s GAGAL -> %08X\n", recomp_modules[i].name, c.r[0]);
""")

    patch(os.path.join(out, "TOOLS", "ci", "switch_compile_check.sh"),
          {"Senran Kagura: Estival Versus": "Mobile Suit Gundam: Extreme VS Force", "SenranEV-Vita": "Gundam-Vita",
           "Senran-Switch": "Gundam-Switch"})
    shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "hle_gundam.c"), hle)
    shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.jpg"), sw)  # ikon NRO 256x256
    tools = os.path.dirname(os.path.abspath(__file__))
    remove_cheats(out)
    remove_parallel(out)
    adapt_profiler(out)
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

    add_m2c_rebase(out)
    add_unlock_cheat(out)
    add_state_perf(out)
    add_hash_lazy(out)
    add_mem_report(out)
    add_mem_dump(out)
    add_save_log(out)
    add_input_log(out)
    add_obj_cache(out)
    add_surface_sync(out)
    add_config_log(out)
    lock_surface_sync(out)
    trim_waste(out)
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
