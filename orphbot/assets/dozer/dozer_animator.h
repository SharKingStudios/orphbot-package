#pragma once
#include "dozer_oled.h"
#include <math.h>
#include <string.h>

// Hardware-independent animation and monochrome compositor. No blocking delays.
// Display: 128x64. Source artwork remains 128x128 for sampling.
// Frame buffer is row-major, MSB-first, NOT native SSD1306 page order.
template <int W = 128, int H = 64> class DozerAnimator {
    static_assert(W == 128 && H == 64, "This version targets 128x64 displays");
public:
    enum class Action : uint8_t { Idle, Hop, Happy, Curious, Sleep, Wave, Ripple };
    enum class Face : uint8_t { Normal, Blink };
    static constexpr size_t FrameBytes = W * H / 8;
    explicit DozerAnimator(uint32_t seed = 0x73b8271u) : rng_(seed ? seed : 1) {}

    void begin(uint32_t now) {
        action_ = Action::Idle; started_ = now; idleTime_ = now; nextBlink_ = now + 1300;
        nextAction_ = now + 1200; lastFrame_ = now; first_ = true; blinking_ = false;
        lastCharacter_ = Action::Idle; lastEffect_ = Action::Idle;
        charactersSinceEffect_ = 0; requiredCharacters_ = 3;
    }
    void trigger(Action a, uint32_t now) {
        action_ = a; started_ = now; nextAction_ = now + 2000;
        if (isCharacter(a)) {
            lastCharacter_ = a;
            if (charactersSinceEffect_ < 4) ++charactersSinceEffect_;
        } else if (isEffect(a)) {
            lastEffect_ = a; charactersSinceEffect_ = 0;
            requiredCharacters_ = uint8_t(3 + randBelow(2));
        }
        // Keep breathing phase continuous across action boundaries.
        blinking_ = false; nextBlink_ = now + 1400;
    }
    void setAutoplay(bool enabled) { autoplay_ = enabled; }
    void setEffects(bool enabled) { effects_ = enabled; }
    void setSleeping(bool sleeping, uint32_t now) {
        if (sleeping == sleeping_) return;
        sleeping_ = sleeping;
        setAutoplay(!sleeping);
        trigger(sleeping ? Action::Sleep : Action::Idle, now);
    }
    void setFrameInterval(uint16_t ms) { interval_ = ms ? ms : 1; }
    Action action() const { return action_; }
    uint8_t* data() { return frame_; }
    const uint8_t* data() const { return frame_; }

    // Call as often as possible. Returns true only when a new frame is rendered.
    bool update(uint32_t now) {
        if (!first_ && uint32_t(now - lastFrame_) < interval_) return false;
        first_ = false; lastFrame_ = now;
        if (!sleeping_ && action_ != Action::Idle && uint32_t(now - started_) >= duration(action_)) {
            trigger(Action::Idle, now); nextAction_ = now + 900 + randBelow(1301);
        }
        if (action_ == Action::Idle && autoplay_ && due(now, nextAction_)) {
            trigger(nextScreensaverAction(), now);
        }
        if (!blinking_ && due(now, nextBlink_)) { blinking_ = true; blinkAt_ = now; }
        if (blinking_ && uint32_t(now - blinkAt_) >= 160) {
            blinking_ = false; nextBlink_ = now + 1800 + randBelow(3000);
        }
        render(now);
        return true;
    }

private:
    uint8_t frame_[FrameBytes]{};
    uint32_t rng_, started_=0, idleTime_=0, nextAction_=0, nextBlink_=0, blinkAt_=0, lastFrame_=0;
    uint16_t interval_ = 50;
    bool first_=true, autoplay_=true, effects_=true, blinking_=false, sleeping_=false;
    Action action_=Action::Idle;
    Action lastCharacter_=Action::Idle, lastEffect_=Action::Idle;
    uint8_t charactersSinceEffect_=0, requiredCharacters_=3;
    static bool isCharacter(Action a) {
        return a==Action::Hop || a==Action::Happy || a==Action::Curious;
    }
    static bool isEffect(Action a) { return a==Action::Wave || a==Action::Ripple; }
    Action nextScreensaverAction() {
        // Only active, expressive actions in the unattended playlist.
        // Sleep stays available for explicit robot events, never autoplay.
        if (effects_ && charactersSinceEffect_ >= requiredCharacters_) {
            if (lastEffect_==Action::Wave) return Action::Ripple;
            if (lastEffect_==Action::Ripple) return Action::Wave;
            return randBelow(2) ? Action::Wave : Action::Ripple;
        }
        const Action pool[]={Action::Hop, Action::Hop, Action::Happy, Action::Happy, Action::Curious};
        Action candidates[5]; uint32_t count=0;
        for (Action a : pool) if (a!=lastCharacter_) candidates[count++]=a;
        return candidates[randBelow(count)];
    }
    static bool due(uint32_t now,uint32_t deadline) { return int32_t(now-deadline)>=0; }
    uint32_t randBelow(uint32_t n) { rng_^=rng_<<13; rng_^=rng_>>17; rng_^=rng_<<5; return rng_%n; }
    static float clamp01(float x) { return x<0 ? 0 : x>1 ? 1 : x; }
    static float smooth(float x) { x=clamp01(x); return x*x*(3-2*x); }
    static float bump(float t,float a,float b) { return t<=a || t>=b ? 0 : sinf(3.14159265f*(t-a)/(b-a)); }
    static int rnd(float x) { return int(x+(x>=0 ? .5f : -.5f)); }
    static uint32_t duration(Action a) {
        switch(a) {
            case Action::Hop: return 1450;
            case Action::Happy: return 2000;
            case Action::Curious: return 2200;
            case Action::Sleep: return 3800;
            case Action::Wave: return 2900;
            case Action::Ripple: return 3400;
            default: return 0;
        }
    }
    static const uint8_t* sprite(Face f) {
        return f == Face::Blink ? dozer_128x128_blink : dozer_128x128;
    }
    static const uint8_t* mask() { return dozer_128x128_mask; }
    static bool bit(const uint8_t* p,int x,int y) { return (pgm_read_byte(p+y*(W/8)+(x>>3)) & (0x80>>(x&7))) != 0; }
    void put(int x,int y,bool v) {
        if (x<0||x>=W||y<0||y>=H) return;
        uint8_t& b=frame_[y*(W/8)+(x>>3)]; uint8_t m=uint8_t(0x80>>(x&7));
        if(v) b|=m; else b&=uint8_t(~m);
    }
    void dot(int x,int y,bool v=true) { put(x,y,v); }
    void spark(int x,int y,int r) {
        for(int i=-r;i<=r;i++) { dot(x+i,y); dot(x,y+i); }
    }
    void zed(int x,int y,int s) {
        for(int i=0;i<=s;i++) { dot(x+i,y); dot(x+i,y+s); dot(x+s-i,y+i); }
    }
    static int bayer(int x,int y) {
        static const uint8_t table[16]={0,8,2,10,12,4,14,6,3,11,1,9,15,7,13,5};
        return table[(y&3)*4+(x&3)];
    }
    static int shade(int signedDistance) {
        // Feather over 20 virtual pixels. Result is a 0..16 coverage level.
        int v=(signedDistance+10)*16/20; return v<0?0:v>16?16:v;
    }
    void render(uint32_t now) {
        const float t=sleeping_ ? .5f+float(uint32_t(now-started_)%2800)/1000.f : float(uint32_t(now-started_))/1000.f;
        const float idle=float(uint32_t(now-idleTime_)%4000)/1000.f;
        const float breathe=sinf(idle*1.5707963f);
        float sx=.85f+.012f*breathe, sy=.73f+.018f*breathe;
        float cx=64, floor=62, lift=0;
        Face face=blinking_ ? Face::Blink : Face::Normal;
        bool wave=effects_ && action_==Action::Wave;
        bool ripple=effects_ && action_==Action::Ripple;
        switch(action_) {
            case Action::Hop: {
                float crouch=bump(t,0,.25f), jump=bump(t,.25f,.95f), land=bump(t,.95f,1.25f);
                lift=12*jump; cx+=8*jump; sx+=.13f*crouch+.11f*land-.05f*jump;
                sy-=.16f*crouch+.12f*land-.045f*jump;
                break;
            }
            case Action::Happy: {
                float a=bump(t,.08f,.78f), b=bump(t,.88f,1.55f);
                lift=10*(a+b); cx+=-7*a+7*b; sx-=.04f*(a+b); sy+=.05f*(a+b);
                break;
            }
            case Action::Curious: {
                float v=sinf(t*5.3f)*bump(t,0,2.2f); cx+=9*v; sy+=.055f*v;
                if(t>.75f&&t<1.f) face=Face::Blink;
                break;
            }
            case Action::Sleep: {
                float q=bump(t,0,3.8f); sx+=.06f*q; sy-=.10f*q;
                face=(t>.25f&&t<3.55f)?Face::Blink:face; break;
            }
            default: break;
        }
        // Inverse-mapped nearest-neighbor sampling keeps the edges 1-bit.
        // Preserve width; cap vertical stretch to keep the beacon on-screen.
        // Source mask spans y=26..99; foot anchor is source y=100.
        const float maxSy=(floor-lift-2.f)/74.f;
        if(sy>maxSy) sy=maxSy;
        int16_t xs[W], ys[H], xWave[W], yWave[H];
        const int center=rnd(cx), anchor=rnd(floor-lift);
        const int qx=rnd(sx*256), qy=rnd(sy*256);
        for(int i=0;i<W;i++) {
            const int u=64+(i-center)*256/qx;
            xs[i]=(u>=0&&u<128)?u:-1;
            xWave[i]=ripple?rnd(11*sinf(i*.095f-t*3.6f)):0;
        }
        for(int i=0;i<H;i++) {
            const int z=100+(i-anchor)*256/qy;
            ys[i]=(z>=0&&z<128)?z:-1;
            yWave[i]=(wave||ripple)?rnd(13*sinf(i*.073f-t*3.f)):0;
        }
        int front=-40;
        if(wave) {
            // Sweep in, hold one full negative, then sweep back to normal.
            float p=t<1.30f?smooth(t/1.30f):t<1.55f?1.f:1.f-smooth((t-1.55f)/1.35f);
            front=rnd(-48+256*p);
        }
        float fade=ripple? smooth(t/.55f)*smooth((3.4f-t)/.55f):0;
        const int fadeQ=rnd(fade*256);
        const uint8_t* art=sprite(face); const uint8_t* silhouette=mask();
        memset(frame_,0,sizeof(frame_));
        for(int y=0;y<H;y++) {
            int vy=y;
            for(int x=0;x<W;x++) {
                int vx=x;
                bool in=xs[x]>=0 && ys[y]>=0 && bit(silhouette,xs[x],ys[y]);
                bool ink=in && bit(art,xs[x],ys[y]);
                bool pixel=ink;
                if(wave) {
                    // XOR a dithered curved wavefront with the complete scene.
                    int level=shade(front-vx-vy/3-yWave[y]);
                    pixel=ink ^ (level>bayer(x,y));
                } else if(ripple) {
                    // Procedural warped halftone field. Opaque mask protects the face.
                    // Local wave is a triangle wave; no per-pixel trigonometry.
                    int p=(vx+vy+xWave[x]+yWave[y]-int(t*35)+512)%42;
                    int triangle=p<21?p:42-p;
                    int level=(int32_t(fadeQ)*(42+14*triangle)+2688)/5376;
                    // Protect the entire mascot; only the background shimmers.
                    pixel=in ? ink : level>bayer(x,y);
                }
                if(pixel) put(x,y,true);
            }
        }
        // Sparse little character effects (none over the shader scene).
        if(action_==Action::Happy) {
            int r=2+rnd(2*bump(t,.1f,1.9f));
            if(t>.1f&&t<1.9f) { spark(8,20,r); spark(119,13,r); spark(108,5,2); }
        }
        if(action_==Action::Sleep&&t>.35f&&t<3.45f) {
            int drift=int((t-.35f)*12)%20; zed(87,16-drift/3,5); zed(102,8-drift/3,6);
        }
    }
};
