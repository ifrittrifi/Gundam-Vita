// Gundam: muat cache shader dari SD. Referensi menyimpannya tetapi tidak pernah memuatnya, sehingga
// semua shader diterjemahkan ulang di setiap sesi. Dipanggil sekali, setelah late_init.
#include <cstdio>
#include <fstream>
#include <string>
static void gundam_load_shader_cache(renderer::State &r) {
    if (r.shaders_path.empty()) return;
    std::error_code ec;
    const auto stamp = r.shaders_path / "gundam-key.txt";
    std::string old_key;
    { std::ifstream in(stamp.string()); in >> old_key; }
    bool usable = old_key == GUNDAM_SHADER_KEY;   // penerjemah shader berubah -> cache lama dibuang
    if (usable) {
        // manifest yang terpotong (game ditutup saat menulis) tidak boleh dibaca
        std::ifstream m((r.shaders_path / "hashs-vk.dat").string(), std::ios::binary | std::ios::ate);
        if (m) {
            const unsigned long long len = static_cast<unsigned long long>(m.tellg());
            size_t count = 0;
            m.seekg(0);
            m.read(reinterpret_cast<char *>(&count), sizeof(count));
            usable = m && count < 100000 && len == sizeof(count) + 8 + count * 64ull;
        }
    }
    if (!usable) fs::remove_all(r.shaders_path, ec);
    fs::create_directories(r.shaders_path, ec);
    { std::ofstream out(stamp.string()); out << GUNDAM_SHADER_KEY << "\n"; }
    const bool ok = usable && renderer::get_shaders_cache_hashs(r);
    std::fprintf(stderr, "[shader] cache SD: %s, %u entri\n", ok ? "dimuat" : "kosong/dibuang",
                 static_cast<unsigned>(r.shaders_cache_hashs.size()));
}
