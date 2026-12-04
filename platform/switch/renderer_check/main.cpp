// NRO uji renderer MesaBO2 untuk proyek Gundam: warna berganti + penghitung FPS. Tombol + untuk keluar.
// Diadaptasi dari examples/demo MesaBO2-Switch (MIT). Belum dikompilasi/diuji.
#include <switch.h>
#include <cmath>
#include <mesabo2/mesabo2.h>

int main() {
    padConfigureInput(1, HidNpadStyleSet_NpadStandard);
    PadState pad;
    padInitializeDefault(&pad);
    mesabo2_guard_init("sdmc:/switch/gundam-renderer-check");
    MesaBo2Config cfg{};
    cfg.app_name = "Gundam Renderer Check";
    cfg.vsync = 1;
    cfg.fps_counter = 1;
    MesaBo2Context ctx;
    if (mesabo2_init(&cfg, &ctx)) return 1;
    float t = 0;
    while (appletMainLoop()) {
        padUpdate(&pad);
        if (padGetButtonsDown(&pad) & HidNpadButton_Plus) break;
        MesaBo2Frame f;
        if (mesabo2_begin_frame(&ctx, &f) != 0) continue;
        t += 0.016f;
        mesabo2_clear(&ctx, &f, 0.1f, 0.2f, 0.5f + 0.4f * std::sin(t), 1.f);
        if (mesabo2_end_frame(&ctx, &f) < 0) break;
    }
    mesabo2_shutdown(&ctx);
    return 0;
}
