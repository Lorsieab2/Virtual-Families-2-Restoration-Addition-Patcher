// Popup lag, Furniture Layering: included after runtime/native/b200layers/b200layers.cpp (the code before the fix, read
// from git, or today's; B200LAYERS_TEST) by tests/test_b200_popup_lag_bench.py, in one translation unit. Each frame
// asks FindStep for every piece in view (LayerKey); this times that for a room of pieces with a few, many and the
// most steps, and prints: the name, microseconds per frame, microseconds per FindStep, a checksum of every step.
#include <stdio.h>

namespace bench {

static double Micros() {
    LARGE_INTEGER c, f;
    QueryPerformanceCounter(&c);
    QueryPerformanceFrequency(&f);
    return (double)c.QuadPart * 1e6 / (double)f.QuadPart;
}

static void Room(unsigned steps, int pieces, int frames) {
    ClearSteps();
    for (unsigned i = 0; i < steps; ++i) SetStep((int)(i * 3 + 1), 0x1B0 + (int)(i % 9), (int)(i % 11) - 5 ? (int)(i % 11) - 5 : 7);
    unsigned h = 2166136261u;
    int calls = 0;
    double t0 = Micros();
    for (int f = 0; f < frames; ++f) {
        for (int p = 0; p < pieces; ++p) {
            int id = p * 2 + 1, item = 0x1B0 + p % 9;              // some with a step, some without
            h = (h ^ (unsigned)FindStep(id, item)) * 16777619u;
            ++calls;
        }
    }
    double t = Micros() - t0;
    printf("layers_steps_%u_pieces_%d %.3f %.4f %08x\n", steps, pieces, t / frames, t / calls, h);
}

}  // namespace bench

int main() {
    bench::Room(8, 120, 20000);
    bench::Room(64, 120, 20000);
    bench::Room(512, 300, 5000);
    return 0;
}
