#include "bgr_conversion.hpp"
#include <chrono>
#include <algorithm>

// Test only. Keep allocation, IPC and correctness checks outside the timed loop.
extern "C" __declspec(dllexport) double measure(const uint8_t* src, uint32_t* dst, int count, int simd, int repetitions) {
    if (simd && !has_shuffle()) return -1;
    std::vector<uint8_t> input(src, src + 3 * count);
    std::vector<uint32_t> output(count);
    auto convert = simd ? shuffle_bgra : original_bgra;
    convert(input, output);
    auto start = std::chrono::steady_clock::now();
    for (int i = 0; i < repetitions; ++i) convert(input, output);
    auto elapsed = std::chrono::steady_clock::now() - start;
    std::copy(output.begin(), output.end(), dst);
    return std::chrono::duration<double, std::milli>(elapsed).count() / repetitions;
}
