#include "dozer_animator.h"

using Anim = DozerAnimator<128, 64>;
extern "C" {
void* dozer_create(uint32_t now) { Anim* a = new Anim(); a->begin(now); a->setFrameInterval(1); return a; }
void dozer_destroy(void* p) { delete static_cast<Anim*>(p); }
void dozer_sleep(void* p, int sleeping, uint32_t now) { static_cast<Anim*>(p)->setSleeping(sleeping != 0, now); }
int dozer_update(void* p, uint32_t now) { return static_cast<Anim*>(p)->update(now); }
const uint8_t* dozer_frame(void* p) { return static_cast<Anim*>(p)->data(); }
void dozer_page_frame(void* p, uint8_t* out) {
    const uint8_t* rows = static_cast<Anim*>(p)->data();
    memset(out, 0, 1024);
    for (int y = 0; y < 64; ++y)
        for (int x = 0; x < 128; ++x)
            if (rows[y * 16 + x / 8] & (0x80 >> (x % 8)))
                out[(y / 8) * 128 + x] |= uint8_t(1u << (y % 8));
}
}
