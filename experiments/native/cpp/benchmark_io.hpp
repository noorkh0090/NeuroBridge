#pragma once

#include <openvino/openvino.hpp>

#include <chrono>
#include <cstdio>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string>

namespace neurobridge {

namespace fs = std::filesystem;

inline ov::Tensor read_fp16(const fs::path& path, const ov::Shape& shape) {
    ov::Tensor tensor(ov::element::f16, shape);
    const auto size = static_cast<std::streamsize>(tensor.get_byte_size());
    std::ifstream file(path, std::ios::binary | std::ios::ate);
    if (!file || file.tellg() != size) {
        throw std::runtime_error("Missing fixture or incorrect byte size: " + path.generic_string());
    }
    file.seekg(0);
    if (!file.read(static_cast<char*>(tensor.data()), size)) {
        throw std::runtime_error("Could not read fixture: " + path.generic_string());
    }
    return tensor;
}

inline void json_string(std::ostream& out, const std::string& value) {
    constexpr char hex[] = "0123456789abcdef";
    out << '"';
    for (unsigned char ch : value) {
        if (ch == '"' || ch == '\\') {
            out << '\\' << static_cast<char>(ch);
        } else if (ch < 0x20) {
            out << "\\u00" << hex[ch >> 4] << hex[ch & 0xF];
        } else {
            out << static_cast<char>(ch);
        }
    }
    out << '"';
}

inline void json_number(std::ostream& out, std::optional<double> value) {
    if (value) {
        out << *value;
    } else {
        out << "null";
    }
}

inline std::string utc_timestamp(const char* format, std::chrono::system_clock::time_point now) {
    using namespace std::chrono;
    const auto whole_seconds = floor<seconds>(now);
    const auto micros = duration_cast<microseconds>(now - whole_seconds).count();
    const auto time = system_clock::to_time_t(whole_seconds);
    const auto* utc = std::gmtime(&time);
    if (utc == nullptr) {
        throw std::runtime_error("Could not format UTC result timestamp.");
    }
    std::ostringstream text;
    text << std::put_time(utc, format) << '.' << std::setfill('0') << std::setw(6) << micros << 'Z';
    return text.str();
}

inline void save_result(const fs::path& path, const std::string& contents) {
    // Exclusive creation preserves earlier validation files.
    std::FILE* file = nullptr;
#ifdef _WIN32
    _wfopen_s(&file, path.c_str(), L"wbx");
#else
    file = std::fopen(path.c_str(), "wbx");
#endif
    if (file == nullptr) {
        throw std::runtime_error("Could not create new result: " + path.generic_string());
    }
    const bool written = std::fwrite(contents.data(), 1, contents.size(), file) == contents.size();
    const bool closed = std::fclose(file) == 0;
    if (!written || !closed) {
        throw std::runtime_error("Could not write complete result: " + path.generic_string());
    }
}

}  // namespace neurobridge
