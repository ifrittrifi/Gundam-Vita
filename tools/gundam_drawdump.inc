/* Diagnostik sementara "badan mobile suit tidak kelihatan": catat SEMUA draw dari beberapa frame battle ke debug.log.
   Bayangannya tampil, jadi draw yang sama (alamat indeks sama) harus bisa dicocokkan antara pass bayangan
   (1536x1536) dan pass utama. Dipicu manual: tekan L3+R3 (maksimal 12 kali per sesi); frame sesudah tekanan yang dicatat. Hapus setelah selesai. */
#include <cstdio>
#ifdef __SWITCH__
extern "C" volatile unsigned gundam_flips;   // switch_hang.inc: naik tiap sceDisplaySetFrameBuf
extern "C" volatile unsigned gundam_dump_requests;   // switch_input.c: naik tiap L3+R3 ditekan
#else
static volatile unsigned gundam_flips;
static volatile unsigned gundam_dump_requests;
#endif

namespace renderer::vulkan {
static void gundam_draw_dump(VKContext &context, int type, uint32_t indices, size_t count, int base_vertex, const MemState &mem) {
    static unsigned frame, draws_now, dumps, n;
    static bool active;
    const unsigned flips = gundam_flips;
    if (flips != frame) {
        const unsigned previous = draws_now;
        if (active) std::fprintf(stderr, "[draw] selesai dump %u: %u draw\n", dumps, n);
        frame = flips;
        draws_now = 0;
        active = previous > 120 && dumps < 12 && dumps < gundam_dump_requests;   // manual: L3+R3
        if (active) {
            dumps++;
            n = 0;
            std::fprintf(stderr, "[draw] mulai dump %u pada flip %u, shader di %s\n", dumps, flips,
                context.state.shaders_path.string().c_str());
        }
    }
    draws_now++;
    if (!active || n >= 800) return;

    const GxmRecordState &r = context.record;
    const SceGxmFragmentProgram &fp = *r.fragment_program.get(mem);
    const SceGxmProgram &gxp = *fp.program.get(mem);
    const auto *fdata = static_cast<const VKFragmentProgram *>(fp.renderer_data.get());
    const auto &vdata = *r.vertex_program.get(mem)->renderer_data;
    const std::string fs = hex_string(fdata->hash).substr(0, 16), vs = hex_string(vdata.hash).substr(0, 16);
    std::fprintf(stderr,
        "[draw] %u.%u rt=%ux%u col=%x ds=%d prim=%x n=%zu idx=%x bv=%d vs=%s fs=%s pipa=%d "
        "tanpawarna=%d cull=%x z=%x/%x fp=%x/%x dua=%x stc=%x blend=%d mask=%x rgb=%d,%d a=%d,%d "
        "discard=%d warna=%d fetch=%d depthrep=%d kosong=%d wm=%.2f klip=%x(%d,%d-%d,%d) vp=%d(%.0f,%.0f) zo=%.3f zs=%.3f tex=%u/%u\n",
        dumps, n++, context.render_target->width, context.render_target->height, r.color_surface.data.address(),
        r.depth_stencil_surface.depth_data ? 1 : 0, type, count, indices, base_vertex, vs.c_str(), fs.c_str(),
        context.current_pipeline != nullptr,
        r.skip_color_output, (unsigned)r.cull_mode, (unsigned)r.front_depth_func, (unsigned)r.front_depth_write_mode,
        (unsigned)r.front_side_fragment_program_mode, (unsigned)r.back_side_fragment_program_mode, (unsigned)r.two_sided,
        (unsigned)r.front_stencil_state_op.func,
        (int)fdata->blending.blendEnable, (unsigned)static_cast<VkColorComponentFlags>(fdata->blending.colorWriteMask),
        (int)fdata->blending.srcColorBlendFactor, (int)fdata->blending.dstColorBlendFactor,
        (int)fdata->blending.srcAlphaBlendFactor, (int)fdata->blending.dstAlphaBlendFactor,
        gxp.is_discard_used(), gxp.is_frag_color_used(), gxp.is_native_color(), gxp.is_depth_replace_used(), gxp.has_no_effect(),
        r.writing_mask, (unsigned)r.region_clip_mode, r.region_clip_min.x, r.region_clip_min.y, r.region_clip_max.x, r.region_clip_max.y,
        (int)r.viewport_flat, r.viewport_flip[0], r.viewport_flip[1], r.z_offset, r.z_scale,
        (unsigned)vdata.texture_count, (unsigned)fdata->texture_count);
}
} // namespace renderer::vulkan
