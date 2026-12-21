#pragma once
#include <algorithm>
#include <cmath>

// Stereo processing in floating point. All storage belongs to the instance.
// The callback performs no allocation, locking, file access or host calls.
namespace eve {
inline double peak(double a, double b) { return std::max(std::abs(a), std::abs(b)); }

struct Biquad {
    double b0{}, b1{}, b2{}, a1{}, a2{}, z1{}, z2{};
    void tune(double rate, double hz, bool high, double q = .70710678) {
        double w = 6.283185307179586 * hz / rate;
        double c = std::cos(w), alpha = std::sin(w)/(2*q), d = 1/(1+alpha);
        b0 = b2 = .5*(high ? 1+c : 1-c)*d;
        b1 = (high ? -2 : 2)*b0;
        a1 = -2*c*d;
        a2 = (1-alpha)*d;
        z1 = z2 = 0;
    }
    double tick(double x) {
        double y = x*b0+z1;
        z1 = b1*x-a1*y+z2;
        z2 = b2*x-a2*y;
        return y;
    }
};

struct StereoEnvelope {
    double level{}, attack{}, release{};
    void tune(double rate, double up, double down) {
        level = 0;
        attack = -std::expm1(-1000/(rate*up));
        release = -std::expm1(-1000/(rate*down));
    }
    double track(double a, double b) {
        double x = peak(a,b);
        level += (x-level)*(x>level ? attack : release);
        return level;
    }
};

struct Channel {
    Biquad sub, low1, low2, harmonicHP, harmonicLP, consonantHP, consonantLP;
    double bottom{}, top{}, source{}, speech{}, band[3]{};
    void prepare(double rate) {
        sub.tune(rate, 34, true);
        low1.tune(rate, 112, false, .5411961);
        low2.tune(rate, 112, false, 1.306563);
        harmonicHP.tune(rate, 123, true);
        harmonicLP.tune(rate, 345, false);
        consonantHP.tune(rate, 1250, true);
        consonantLP.tune(rate, 3850, false);
        bottom = top = 0;
    }
    void analyze(double input) {
        source = low2.tick(low1.tick(sub.tick(input)));
        speech = consonantLP.tick(consonantHP.tick(input));
    }
    void split(double x, double norm, double strength, double articulation,
               double lowCoeff, double highCoeff) {
        // A band-limited parallel branch makes second and third partials.
        // The shared envelope keeps inter-channel level differences intact.
        double t = std::clamp(source*norm, -1.5, 1.5);
        double partials = source*t*(.78 + .54*t);
        double added = harmonicLP.tick(harmonicHP.tick(partials));
        double wet = x + strength*added + articulation*speech;
        // Complementary residuals sum exactly to wet at unity gain.
        bottom += lowCoeff*(wet-bottom);
        top += highCoeff*(wet-top);
        band[0] = bottom;
        band[1] = top-bottom;
        band[2] = wet-top;
    }
    double mix(const double *g) const {
        return band[0]*g[0] + band[1]*g[1] + band[2]*g[2];
    }
};

class Processor {
    Channel lr[2];
    StereoEnvelope bass, voice, env[3];
    double lowCoeff{}, highCoeff{}, release{}, smooth{};
    double controls[3]{};
    // A 1.5 ms look-ahead window up to 384 kHz. Peak gain is linked L/R.
    double delay[2][576]{};
    int pos{}, length{}, hold{}, ramp{};
    double limiter{1}, goal{1};
    double limit(double amplitude) {
        constexpr double ceiling = .891250938; // -1 dBFS sample peak
        double target = amplitude > ceiling ? ceiling/amplitude : 1.;
        if (target < goal) {
            goal = target;
            // Keep any closer deadline already in flight.
            if (!ramp) ramp = length;
            hold = length;
        } else if (target < 1. && target <= limiter) {
            hold = length;
        }
        if (ramp) {
            limiter += (goal-limiter)/ramp;
            --ramp;
        } else if (hold > 0) {
            --hold;
        } else {
            goal = limiter += (1-limiter)*release;
        }
        return limiter;
    }
public:
    void prepare(double rate, const float* p) {
        rate = std::isfinite(rate) ? std::clamp(rate, 12000., 384000.) : 48000.;
        for (auto &channel: lr) channel.prepare(rate);
        bass.tune(rate, 3, 95);
        voice.tune(rate, 2, 65);
        env[0].tune(rate, 9, 155);
        env[1].tune(rate, 14, 175);
        env[2].tune(rate, 2, 85);
        lowCoeff = -std::expm1(-6.283185307179586*185/rate);
        highCoeff = -std::expm1(-6.283185307179586*4300/rate);
        release = -std::expm1(-1/(.080*rate));
        smooth = -std::expm1(-1/(.018*rate));
        length = int(.0015*rate+.5);
        for (auto &line: delay) std::fill_n(line, length, 0.);
        pos = hold = ramp = 0;
        limiter = goal = 1;
        for (int k=0;k<3;k++) controls[k] = p[k];
    }
    int latency() const { return length; }
    void process(float** in, float** out, int frames, const float* target) {
        constexpr double knee[] = {.22, .27, .145};
        constexpr double makeup[] = {.49, .37, .22};
        for (int n=0;n<frames;++n) {
            for (int k=0;k<3;k++) controls[k] += smooth*(target[k]-controls[k]);
            double x[2];
            for (int c=0;c<2;c++) {
                float v = in[c][n];
                x[c] = std::isfinite(v) ? std::clamp(double(v),-32.,32.) : 0.;
                lr[c].analyze(x[c]);
            }
            double b = bass.track(lr[0].source, lr[1].source);
            double s = voice.track(lr[0].speech, lr[1].speech);
            double norm = 1/(1.12*b+.025);
            double depth = controls[0]*.94/(1+2.4*b);
            double clarity = controls[1]*.66/(1+6*s);
            for (int c=0;c<2;c++) lr[c].split(x[c],norm,depth,clarity,lowCoeff,highCoeff);

            double gain[3];
            for (int k=0;k<3;k++) {
                double v = env[k].track(lr[0].band[k],lr[1].band[k]);
                // Smooth knee around the reference level. Bound quiet lift
                // and taper it to zero near silence to avoid raising hiss.
                double ratio = v/knee[k];
                double correction = makeup[k]*(1-ratio)/(1+.64*ratio);
                gain[k] = 1 + controls[2]*correction*(v/(v+.004));
            }
            double l = lr[0].mix(gain), r = lr[1].mix(gain);
            double g = limit(peak(l,r));
            // A second transient can arrive during release, while a previous
            // peak is still in the delay. Enforce the ceiling on the actual
            // pair leaving the ring as well, preserving stereo balance.
            double leaving = peak(delay[0][pos],delay[1][pos]);
            if (leaving*g > .891250938) g = .891250938/leaving;
            out[0][n] = float(delay[0][pos]*g);
            out[1][n] = float(delay[1][pos]*g);
            delay[0][pos] = l;
            delay[1][pos] = r;
            if (++pos == length) pos = 0;
        }
    }
};
}
