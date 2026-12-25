// Offline regression: c++ -std=c++17 -O2 test.cpp -o test && ./test
#include "plugin.cpp"
#include <cassert>
#include <complex>
#include <iostream>
#include <vector>

struct Stereo {
    std::vector<float> l, r;
    explicit Stereo(int n) : l(n), r(n) {}
};

Stereo run(Stereo &input, int rate, float depth, float clarity, float dynamics, int block=257) {
    Effect* fx = VSTPluginMain(nullptr);
    assert(fx && fx->magic == 0x56737450 && fx->parameters == 3);
    fx->dispatch(fx,0,0,0,nullptr,0);
    fx->dispatch(fx,10,0,0,nullptr,float(rate));
    fx->set(fx,0,depth);
    fx->set(fx,1,clarity);
    fx->set(fx,2,dynamics);
    fx->dispatch(fx,12,0,1,nullptr,0);
    int n = int(input.l.size());
    Stereo output(n);
    for (int i=0; i<n; i+=block) {
        float* src[] = {input.l.data()+i,input.r.data()+i};
        float* dst[] = {output.l.data()+i,output.r.data()+i};
        fx->replace(fx,src,dst,std::min(n-i,block));
    }
    fx->dispatch(fx,1,0,0,nullptr,0);
    for (int i=0;i<n;i++) {
        assert(std::abs(output.l[i]) <= .891252 && std::abs(output.r[i]) <= .891252);
    }
    return output;
}

double amplitude(const Stereo &x, int hz) {
    int n = int(x.l.size());
    std::complex<double> coeff{};
    for (int i=n/2;i<n;i++) coeff += double(x.l[i])*std::polar(1.,6.28318530718*hz*i/n);
    return std::abs(coeff)*4/n;
}

int main() {
    for (int rate: {32000,44100,48000,96000,192000,384000}) {
        Stereo x(rate);
        auto silence=run(x,rate,1,1,1);
        assert(silence.l==x.l && silence.r==x.r);
        for (int i=0;i<rate;i++) x.l[i]=.25f*std::sin(6.28318530718*60*i/rate);
        auto neutral=run(x,rate,0,0,0);
        int delay = int(.0015*rate+.5);
        for (int i=delay;i<rate;i++) assert(std::abs(neutral.l[i]-x.l[i-delay])<1e-7f);
        auto bass=run(x,rate,.55f,0,0);
        auto different=run(x,rate,.55f,0,0,64);
        assert(different.l==bass.l && bass.r==x.r);
        assert(amplitude(bass,120)>.005 && amplitude(bass,180)>.001);
        std::cout<<rate<<" Hz  120/180 Hz: "<<amplitude(bass,120)<<" "<<amplitude(bass,180)<<"\n";
        for (int i=0;i<rate;i++) x.l[i]=.08f*std::sin(6.28318530718*2300*i/rate);
        assert(amplitude(run(x,rate,0,.7f,0),2300)>.093);
        assert(amplitude(run(x,rate,0,0,1),2300)>.087);
        for (int i=0;i<rate;i++) {
            x.l[i]=i%313==0 ? 7.f : 1.2f*std::sin(6.28318530718*317*i/rate);
            x.r[i]=-x.l[i]*.5f;
        }
        auto stress=run(x,rate,0,0,0);
        for (int i=0;i<rate;i++) assert(stress.r[i]==-.5f*stress.l[i]);
        x.l[3]=NAN; x.r[11]=INFINITY;
        auto bounded=run(x,rate,1,1,1);
        assert(amplitude(bounded,317)>.1);
    }
}
