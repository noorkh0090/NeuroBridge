#pragma once
#include <windows.h>
#include <optional>

namespace capture_color {
inline void pack(const unsigned char* base, size_t pitch, unsigned char* out,
                 int width, int height, bool bgr) {
    const int red = bgr ? 2 : 0;
    for (int y = 0; y < height; ++y) {
        auto* in = base + size_t(y) * pitch;
        for (int x = 0; x < width; ++x, in += 4, out += 3) {
            out[red] = in[2];
            out[1] = in[1];
            out[2 - red] = in[0];
        }
    }
}

inline std::optional<unsigned> marker(const unsigned char* rgb, int width, bool bgr,
                                      COLORREF swatch, COLORREF background) {
    const int red = bgr ? 2 : 0;
    const auto pixel = [&](int x, int y, COLORREF color) {
        const auto i = (size_t(y) * width + x) * 3;
        return rgb[i + red] == GetRValue(color) && rgb[i + 1] == GetGValue(color) && rgb[i + 2 - red] == GetBValue(color);
    };
    if (!pixel(24, 24, swatch) || !pixel(4, 4, background)) return {};
    unsigned marker = 0;
    for (int bit = 0; bit < 32; ++bit) {
        const int x = 12 + 12 * bit;
        if (pixel(x, 55, RGB(255, 255, 255))) marker |= 1u << bit;
        else if (!pixel(x, 55, RGB(0, 0, 0))) return {};
    }
    const unsigned id = marker & 0xffff;
    if ((marker >> 16) != ((~id) & 0xffffu)) return {};
    return id;
}
}  // namespace capture_color
