#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <string>
#include <ctime>
using gs_u128 = unsigned __int128;
using gs_s128 = __int128;
template <int L> struct GsimWideT { uint64_t l[L]; };
#include "/home/abc/gsim-sv-proto-p3/gen/eir/rt/helpers.inc"

static double now() { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return ts.tv_sec + ts.tv_nsec*1e-9; }
static GsimWideT<16> a16[8];
static GsimWideT<3> a3[8];
static GsimWideT<4> a4[8];
int main(){
  for(int i=0;i<8;i++){ for(int j=0;j<16;j++){a16[i].l[j]=0x9e3779b97f4a7c15ULL*(i+1)+j;} for(int j=0;j<3;j++) a3[i].l[j]=a16[i].l[j]; for(int j=0;j<4;j++) a4[i].l[j]=a16[i].l[j]; }
  const long N=20000000;
  volatile uint64_t sink=0;
  double t;
  t=now(); for(long i=0;i<N;i++){ sink ^= gs_w_shr_const<16>(a16[i&7], (int)(i&1023), 1017).l[0]; } t=now()-t;
  printf("shr_const<16> lane0      %.3f ns\n", t*1e9/N);
  t=now(); for(long i=0;i<N;i++){ GsimWideT<16> r=gs_w_shr_const<16>(a16[i&7], (int)(i&1023), 1017); for(int j=0;j<16;j++) sink^=r.l[j]; } t=now()-t;
  printf("shr_const<16> full       %.3f ns\n", t*1e9/N);
  t=now(); for(long i=0;i<N;i++){ sink ^= gs_w_mask<16>(a16[i&7], 1017).l[0]; } t=now()-t;
  printf("mask<16> lane0           %.3f ns\n", t*1e9/N);
  t=now(); for(long i=0;i<N;i++){ GsimWideT<16> r=gs_w_mask<16>(a16[i&7], (int)(i&1023)); for(int j=0;j<16;j++) sink^=r.l[j]; } t=now()-t;
  printf("mask<16> full            %.3f ns\n", t*1e9/N);
  t=now(); for(long i=0;i<N;i++){ sink ^= gs_w_mask<3>(a3[i&7], 191).l[0]; } t=now()-t;
  printf("mask<3> lane0            %.3f ns\n", t*1e9/N);
  t=now(); for(long i=0;i<N;i++){ GsimWideT<3> r=gs_w_mask<3>(a3[i&7], (int)(i&255)); for(int j=0;j<3;j++) sink^=r.l[j]; } t=now()-t;
  printf("mask<3> full             %.3f ns\n", t*1e9/N);
  t=now(); for(long i=0;i<N;i++){ sink ^= gs_w_shl<3>(a3[i&7], gs_w_from64<3>((uint64_t)(i&127)), 191).l[0]; } t=now()-t;
  printf("shl<3> lane0             %.3f ns\n", t*1e9/N);
  t=now(); for(long i=0;i<N;i++){ GsimWideT<3> r=gs_w_shl<3>(a3[i&7], gs_w_from64<3>((uint64_t)(i&127)), 191); for(int j=0;j<3;j++) sink^=r.l[j]; } t=now()-t;
  printf("shl<3> full              %.3f ns\n", t*1e9/N);
  t=now(); for(long i=0;i<N;i++){ sink ^= gs_w_shr_const<3>(a3[i&7], (int)(i&127), 191).l[0]; } t=now()-t;
  printf("shr_const<3> lane0       %.3f ns\n", t*1e9/N);
  t=now(); for(long i=0;i<N;i++){ GsimWideT<4> r=gs_w_mask<4>(a4[i&7], (int)(i&255)); for(int j=0;j<4;j++) sink^=r.l[j]; } t=now()-t;
  printf("mask<4> full             %.3f ns\n", t*1e9/N);
  printf("sink=%llu\n",(unsigned long long)sink);
}
