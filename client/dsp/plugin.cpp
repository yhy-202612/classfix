// Minimal 64-bit host ABI. No SDK, editor, file access or shared audio state.
#include "processor.h"
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <new>
#include <xmmintrin.h>

namespace {
using Word = std::intptr_t;
struct Effect;
using Dispatch = Word (*)(Effect*, int, int, Word, void*, float);
using Audio = void (*)(Effect*, float**, float**, int);
struct Effect {
    int magic = 0x56737450;
    Dispatch dispatch{};
    Audio accumulate{};
    void (*set)(Effect*,int,float){};
    float (*get)(Effect*,int){};
    int programs = 1, parameters = 3, inputs = 2, outputs = 2, flags = 16;
    Word reserved[2]{};
    int latency{}, quality[2]{};
    float ratio = 1;
    void* object{};
    void* host{};
    int id = 0x45765431, version = 100;
    Audio replace{};
    void* doubles{};
    char padding[56]{};
};
static_assert(sizeof(Effect)==192 && sizeof(int)==4 && std::atomic<float>::is_always_lock_free);

struct Instance {
    Effect api;
    eve::Processor dsp;
    std::atomic<float> knobs[3]{.55f,.40f,.50f};
    float sampleRate = 48000;
    void read(float* p) {
        for (int k=0;k<3;k++) p[k]=knobs[k].load(std::memory_order_relaxed);
    }
    void reset() {
        float p[3];
        read(p);
        dsp.prepare(sampleRate,p);
        api.latency = dsp.latency();
    }
};
Instance& instance(Effect* fx) { return *static_cast<Instance*>(fx->object); }
float get(Effect* fx, int k) {
    return unsigned(k)<3 ? instance(fx).knobs[k].load(std::memory_order_relaxed) : 0;
}
void set(Effect* fx, int k, float x) {
    if (unsigned(k)<3 && std::isfinite(x))
        instance(fx).knobs[k].store(std::clamp(x,0.f,1.f),std::memory_order_relaxed);
}
Word dispatch(Effect* fx, int op, int k, Word value, void* data, float opt) {
    auto& me = instance(fx);
    const char* names[] = {"Depth","Clarity","Control"};
    auto write = [data](const char* str) {
        if (!data) return 0;
        std::memcpy(data,str,std::strlen(str)+1);
        return 1;
    };
    switch(op) {
    case 0: return 1;
    case 1: delete &me; return 1;
    case 5: return write("Default");
    case 6: return write("%");
    case 7: {
        char buf[8];
        std::snprintf(buf,sizeof(buf),"%d",int(100*get(fx,k)+.5f));
        return write(buf);
    }
    case 8: return unsigned(k)<3 ? write(names[k]) : 0;
    case 10: me.sampleRate=opt; me.reset(); return 1;
    case 11: return 1;
    case 12: if (value) me.reset(); return 1;
    case 26: return unsigned(k)<3;
    case 35: return 1;
    case 45: case 48: return write("EveTech Audio");
    case 47: return write("EveTech");
    case 49: return 100;
    case 58: return 2400;
    default: return 0;
    }
}
void process(Effect* fx,float** in,float** out,int frames) {
    if (!in || !out || !in[0] || !in[1] || !out[0] || !out[1] || frames<=0) return;
    auto& me=instance(fx);
    float p[3];
    me.read(p);
    const unsigned csr = _mm_getcsr();
    _mm_setcsr(csr | 0x8040); // Flush denormals in long silent tails.
    me.dsp.process(in,out,frames,p);
    _mm_setcsr(csr);
}
}
#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT __attribute__((visibility("default")))
#endif
extern "C" EXPORT Effect* VSTPluginMain(Dispatch) {
    auto* me = new(std::nothrow) Instance;
    if (!me) return nullptr;
    me->api.object = me;
    me->api.dispatch = dispatch;
    me->api.replace = process;
    me->api.set = set;
    me->api.get = get;
    me->reset();
    return &me->api;
}
