// BGR24 to straight-alpha BGRA. Use the same stream state for consecutive frames.
#include <nvVideoEffects.h>
#include <cstdio>
#include <cstdlib>
#include <vector>
#include <unistd.h>

static void check(NvCV_Status status, const char* step) {
    if (status != NVCV_SUCCESS) {
        std::fprintf(stderr, "Maxine VFX %s failed (%d)\n", step, int(status));
        std::exit(1);
    }
}

int main(int argc, char** argv) {
    if (argc != 4) return 2;
    int w = std::atoi(argv[1]), h = std::atoi(argv[2]);
    if (w < 1 || h < 1 || w > 4096 || h > 4096) return 2;
    FILE* out = fdopen(dup(STDOUT_FILENO), "wb");
    if (!out || dup2(STDERR_FILENO, STDOUT_FILENO) < 0) return 1;
    const size_t pixels = size_t(w) * h;
    std::vector<unsigned char> rgb(pixels*3), alpha(pixels), frame(pixels*4);
    NvCVImage input, mask, gpuInput, gpuMask;
    NvVFX_Handle fx{};
    NvVFX_StateObjectHandle state{};
    CUstream stream{};
    check(NvVFX_CudaStreamCreate(&stream), "stream");
    check(NvVFX_CreateEffect("GreenScreen", &fx), "create");
    check(NvVFX_SetString(fx, NVVFX_MODEL_DIRECTORY, argv[3]), "model path");
    check(NvVFX_SetCudaStream(fx, NVVFX_CUDA_STREAM, stream), "set stream");
    check(NvCVImage_Init(&input, w, h, w*3, rgb.data(), NVCV_BGR, NVCV_U8, NVCV_CHUNKY, NVCV_CPU), "input");
    check(NvCVImage_Init(&mask, w, h, w, alpha.data(), NVCV_A, NVCV_U8, NVCV_CHUNKY, NVCV_CPU), "mask");
    check(NvCVImage_Alloc(&gpuInput,w,h,NVCV_BGR,NVCV_U8,NVCV_CHUNKY,NVCV_GPU,0), "GPU input");
    check(NvCVImage_Alloc(&gpuMask,w,h,NVCV_A,NVCV_U8,NVCV_CHUNKY,NVCV_GPU,0), "GPU mask");
    check(NvVFX_SetImage(fx, NVVFX_INPUT_IMAGE, &gpuInput), "bind input");
    check(NvVFX_SetImage(fx, NVVFX_OUTPUT_IMAGE, &gpuMask), "bind output");
    check(NvVFX_Load(fx), "load");
    check(NvVFX_AllocateState(fx, &state), "state");
    check(NvVFX_SetStateObjectHandleArray(fx, NVVFX_STATE, &state), "tracking");
    while (auto count = std::fread(rgb.data(), 1, rgb.size(), stdin)) {
        if (count != rgb.size()) return 1;
        check(NvCVImage_Transfer(&input, &gpuInput, 1.f, stream, nullptr), "upload");
        check(NvVFX_Run(fx, 0), "segment");
        check(NvCVImage_Transfer(&gpuMask, &mask, 1.f, stream, nullptr), "download");
        check(NvVFX_CudaStreamSynchronize(stream), "synchronize");
        for (size_t i = 0; i < pixels; ++i) {
            for (int c = 0; c < 3; ++c) frame[4*i+c] = alpha[i] ? rgb[3*i+c] : 0;
            frame[4*i+3] = alpha[i];
        }
        if (std::fwrite(frame.data(), 1, frame.size(), out) != frame.size() || std::fflush(out)) return 1;
    }
    NvVFX_DeallocateState(fx, state);
    NvVFX_DestroyEffect(fx);
    NvVFX_CudaStreamDestroy(stream);
    return std::ferror(stdin) ? 1 : 0;
}
