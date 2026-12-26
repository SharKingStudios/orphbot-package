#include "dozer_animator.h"
#include <cstdio>
#include <cassert>
using Anim=DozerAnimator<128,64>;
int main(){
 Anim a; a.begin(0); a.setAutoplay(false); a.trigger(Anim::Action::Ripple,0);
 Anim b; b.begin(0); b.setAutoplay(false); b.trigger(Anim::Action::Idle,0);
 FILE* f=fopen("ripple.bin","wb"); assert(f);
 unsigned prev=0,maxStep=0;
 for(unsigned t=0;t<=3400;t+=50){
  a.update(t); b.update(t);
  unsigned changes=0;
  for(unsigned i=0;i<Anim::FrameBytes;i++) changes+=__builtin_popcount(unsigned(a.data()[i]^b.data()[i]));
  unsigned step=changes>prev?changes-prev:prev-changes; if(step>maxStep)maxStep=step;
  if(t==0||t==3400)assert(changes==0);
  fwrite(a.data(),1,Anim::FrameBytes,f); prev=changes;
 }
 fclose(f); printf("Maximum frame-to-frame change in shader-vs-idle pixel count: %u\n",maxStep);
}
