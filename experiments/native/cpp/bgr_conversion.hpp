#pragma once
#include <cstdint>
#include <vector>
#include <intrin.h>
#include <tmmintrin.h>

inline void original_bgra(const std::vector<uint8_t>& bgr, std::vector<uint32_t>& bgra) {
    for (size_t i = 0; i < bgra.size(); ++i)
        bgra[i] = uint32_t(bgr[3*i]) | (uint32_t(bgr[3*i+1]) << 8) |
            (uint32_t(bgr[3*i+2]) << 16) | 0xff000000u;
}

inline bool has_shuffle() {
    int cpu[4]{};
    __cpuid(cpu, 1);
    return (cpu[2] & (1 << 9)) != 0;
}

inline void shuffle_bgra(const std::vector<uint8_t>& bgr, std::vector<uint32_t>& bgra) {
    const auto shuffle = _mm_setr_epi8(0,1,2,-1,3,4,5,-1,6,7,8,-1,9,10,11,-1);
    const auto alpha = _mm_set1_epi32(0xff000000u);
    size_t i = 0;
    // A load spans 16 bytes even though only 12 contribute to the result.
    for (; i + 6 <= bgra.size(); i += 4) {
        auto bytes = _mm_loadu_si128(reinterpret_cast<const __m128i*>(bgr.data() + 3*i));
        _mm_storeu_si128(reinterpret_cast<__m128i*>(bgra.data() + i),
                         _mm_or_si128(_mm_shuffle_epi8(bytes, shuffle), alpha));
    }
    for (; i < bgra.size(); ++i)
        bgra[i] = uint32_t(bgr[3*i]) | (uint32_t(bgr[3*i+1]) << 8) |
            (uint32_t(bgr[3*i+2]) << 16) | 0xff000000u;
}
