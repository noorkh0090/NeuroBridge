// Opt-in ESPCN reconstruction. Contiguous FP32 planes, interleaved CbCr and BGR8.
#include <immintrin.h>
#include <cstdint>
#include <cstring>

static __m256i quantize(__m256 x) {
    return _mm256_cvtps_epi32(_mm256_max_ps(_mm256_setzero_ps(),
                              _mm256_min_ps(x, _mm256_set1_ps(255.f))));
}

static __m256i channel(__m256 y, __m256 cb, __m256 cr, const float* m) {
    const auto bias = _mm256_fmadd_ps(cr, _mm256_set1_ps(m[2]), _mm256_set1_ps(m[3]));
    const auto chroma = _mm256_fmadd_ps(cb, _mm256_set1_ps(m[1]), bias);
    return quantize(_mm256_fmadd_ps(y, _mm256_set1_ps(m[0]), chroma));
}

extern "C" __declspec(dllexport) int reconstruct(const float* luma, const float* uv,
        const float* lut, const float* matrix, uint8_t* out, int count) {
    if (count <= 0 || count % 8 || _MM_GET_ROUNDING_MODE() != _MM_ROUND_NEAREST) return 0;
    const auto offsets = _mm256_setr_epi32(0,2,4,6,8,10,12,14);
    const auto pack = _mm_setr_epi8(0,1,2,4,5,6,8,9,10,12,13,14,-1,-1,-1,-1);
    for (int i = 0; i < count; i += 8) {
        const auto code = quantize(_mm256_mul_ps(_mm256_loadu_ps(luma+i), _mm256_set1_ps(255.f)));
        const auto y = _mm256_i32gather_ps(lut, code, 4);
        const auto cb = _mm256_i32gather_ps(uv+2*i, offsets, 4);
        const auto cr = _mm256_i32gather_ps(uv+2*i+1, offsets, 4);
        const auto b = channel(y, cb, cr, matrix);
        const auto g = channel(y, cb, cr, matrix+4);
        const auto r = channel(y, cb, cr, matrix+8);
        const auto bgr = _mm256_or_si256(b, _mm256_or_si256(_mm256_slli_epi32(g,8), _mm256_slli_epi32(r,16)));
        const auto lo = _mm_shuffle_epi8(_mm256_castsi256_si128(bgr), pack);
        const auto hi = _mm_shuffle_epi8(_mm256_extracti128_si256(bgr,1), pack);
        std::memcpy(out+3*i, &lo, 12);
        std::memcpy(out+3*i+12, &hi, 12);
    }
    return 1;
}
