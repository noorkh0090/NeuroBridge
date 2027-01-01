#include "capture_color.hpp"

// Host-array test bridge. Reject invalid dimensions before touching caller memory.
extern "C" __declspec(dllexport) int pack_frame(const unsigned char* src, size_t pitch,
                                               unsigned char* dst, int w, int h, int bgr) {
    if (!src || !dst || w <= 0 || h <= 0 || pitch < size_t(w) * 4) return 0;
    capture_color::pack(src, pitch, dst, w, h, bgr != 0);
    return 1;
}

extern "C" __declspec(dllexport) int decode_frame(const unsigned char* src, int w, int h, int bgr) {
    if (!src || w < 385 || h < 56) return -1;
    auto id = capture_color::marker(src, w, bgr != 0, RGB(212, 49, 100), RGB(25, 82, 146));
    return id ? int(*id) : -1;
}
