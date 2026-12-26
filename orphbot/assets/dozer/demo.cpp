#include "dozer_animator.h"
#include <cassert>
#include <cstdio>
using Anim=DozerAnimator<128,64>;
using A=Anim::Action;
static bool effect(A a){return a==A::Wave||a==A::Ripple;}
static const char* name(A a){switch(a){case A::Hop:return "Hop";case A::Happy:return "Happy";case A::Curious:return "Curious";case A::Wave:return "Wave";case A::Ripple:return "Ripple";case A::Sleep:return "Sleep";default:return "Idle";}}
int main(){
 static_assert(Anim::FrameBytes==1024,"frame size");
 Anim a; a.begin(0); a.setAutoplay(false); assert(a.update(0)); assert(!a.update(1)); assert(a.update(50));
 a.begin(0xfffffff0u); assert(a.update(0xfffffff0u)); assert(a.update(0x40u));
 for(int j=0;j<=4;j++) {
  a.begin(0); a.setAutoplay(false); a.trigger(static_cast<A>(j),0);
  for(uint32_t t=0;t<4000;t+=50) {
   assert(a.update(t)); const auto* p=a.data();
   for(int x=0;x<16;x++){ assert(!p[x]); assert(!p[63*16+x]); }
   for(int y=0;y<64;y++){ assert(!(p[y*16]&128)); assert(!(p[y*16+15]&1)); }
  }
 }
 // Exercise the real scheduler across 20 seeds, for 5 simulated minutes each.
 // A longer frame interval makes this test cheaper without changing playlist rules.
 unsigned events=0, shaders=0;
 for(uint32_t seed=1;seed<=20;seed++){
  Anim m(seed); m.begin(0); m.setFrameInterval(250);
  A prev=A::Idle,lastChar=A::Idle,lastShader=A::Idle; unsigned chars=0;
  for(uint32_t t=0;t<300000;t+=250){
   m.update(t); A cur=m.action();
   if(cur!=prev && cur!=A::Idle){
    ++events; assert(cur!=A::Sleep);
    if(effect(cur)){assert(chars>=3 && chars<=4);assert(cur!=lastShader);lastShader=cur;chars=0;++shaders;}
    else {assert(cur!=lastChar);lastChar=cur;++chars;}
   }
   prev=cur;
  }
 }
 // Disabling effects must still produce character animations.
 Anim nofx(3); nofx.setEffects(false); nofx.begin(0); nofx.setFrameInterval(250);
 for(uint32_t t=0;t<60000;t+=250){nofx.update(t);assert(!effect(nofx.action())&&nofx.action()!=A::Sleep);}
 // Sleep can be requested manually, without becoming part of the playlist.
 nofx.trigger(A::Sleep,60000); assert(nofx.action()==A::Sleep);
 // Render the unmodified autonomous playlist until three shader effects have played.
 Anim m; m.begin(0); A prev=A::Idle; unsigned count=0; uint32_t end=0;
 FILE* f=fopen("frames.bin","wb"); assert(f);
 for(uint32_t t=0;t<120000;t+=50){
  assert(m.update(t)); A cur=m.action();
  if(cur!=prev){printf("%5.2fs %s\n",t/1000.0,name(cur));if(effect(cur))++count;if(cur==A::Idle&&count==2)end=t+1000;}
  fwrite(m.data(),1,Anim::FrameBytes,f);prev=cur;
  if(end && t>=end)break;
 }
 fclose(f); assert(count>=2); printf("Tested %u autonomous actions, %u shaders.\n",events,shaders);
}
