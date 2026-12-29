// One 48 kHz mono float stream in and out. Build against the user's Linux AFX SDK.
#include <nvAudioEffects.h>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <vector>
#include <unistd.h>

static void check(NvAFX_Status status, const char* step) {
    if (status != NVAFX_STATUS_SUCCESS) {
        std::fprintf(stderr, "Maxine AFX %s failed (%d)\n", step, int(status));
        std::exit(1);
    }
}

int main(int argc, char** argv) {
    if (argc != 3) return 2;
    // Keep diagnostics from native dependencies out of the media stream.
    FILE* out = fdopen(dup(STDOUT_FILENO), "wb");
    if (!out || dup2(STDERR_FILENO, STDOUT_FILENO) < 0) return 1;
    NvAFX_Handle fx{};
    check(NvAFX_CreateEffect(argv[1], &fx), "create");
    check(NvAFX_SetString(fx, NVAFX_PARAM_MODEL_PATH, argv[2]), "model");
    check(NvAFX_SetU32(fx, NVAFX_PARAM_INPUT_SAMPLE_RATE, 48000), "rate");
    check(NvAFX_SetU32(fx, NVAFX_PARAM_NUM_STREAMS, 1), "streams");
    check(NvAFX_Load(fx), "load");
    unsigned frame = 0, output = 0;
    check(NvAFX_GetU32(fx, NVAFX_PARAM_NUM_SAMPLES_PER_INPUT_FRAME, &frame), "input");
    check(NvAFX_GetU32(fx, NVAFX_PARAM_NUM_SAMPLES_PER_OUTPUT_FRAME, &output), "output");
    if (!frame || frame > 48000 || frame != output) return 1;
    std::vector<float> src(frame), dst(frame);
    const float* in = src.data();
    float* samples = dst.data();
    while (auto count = std::fread(src.data(), sizeof(float), frame, stdin)) {
        std::fill(src.begin() + count, src.end(), 0.f);
        check(NvAFX_Run(fx, &in, &samples, frame, 1), "process");
        for (auto& sample : dst)
            sample = std::isfinite(sample) ? std::clamp(sample, -1.f, 1.f) : 0.f;
        if (std::fwrite(samples, sizeof(float), count, out) != count || std::fflush(out)) return 1;
    }
    check(NvAFX_DestroyEffect(fx), "close");
    return std::ferror(stdin) ? 1 : 0;
}
