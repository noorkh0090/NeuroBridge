#include "manifest_tolerances.hpp"

#include <openvino/core/type/float16.hpp>
#include <openvino/openvino.hpp>

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

namespace fs = std::filesystem;
using Clock = std::chrono::steady_clock;

struct Resolution {
    std::size_t width;
    std::size_t height;

    std::string name() const {
        return std::to_string(width) + "x" + std::to_string(height);
    }
};

struct Comparison {
    std::size_t elements = 0;
    std::size_t mismatched_elements = 0;
    std::size_t nonfinite_elements = 0;
    std::optional<double> max_absolute_error;
};

struct Result {
    Resolution resolution;
    std::string device;
    std::string full_device_name;
    std::vector<std::string> execution_devices;
    std::optional<double> compilation_ms;
    std::optional<double> first_inference_ms;
    std::optional<Comparison> comparison;
    std::string error;

    bool passed() const {
        return comparison && comparison->mismatched_elements == 0 && error.empty();
    }
};

constexpr std::array<Resolution, 2> resolutions{{{224, 224}, {1024, 576}}};
const ov::Shape output_shape{1, 48};

double elapsed_ms(Clock::time_point start) {
    return std::chrono::duration<double, std::milli>(Clock::now() - start).count();
}

ov::Tensor read_fp16(const fs::path& path, const ov::Shape& shape) {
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

Comparison compare(const ov::Tensor& actual, const ov::Tensor& reference) {
    if (actual.get_shape() != reference.get_shape() || actual.get_element_type() != ov::element::f16) {
        throw std::runtime_error("Inference output must match the reference FP16 shape and type.");
    }

    Comparison result;
    result.elements = reference.get_size();
    const auto* values = actual.data<ov::float16>();
    const auto* expected = reference.data<ov::float16>();
    for (std::size_t i = 0; i < result.elements; ++i) {
        const double value = static_cast<float>(values[i]);
        const double target = static_cast<float>(expected[i]);
        if (!std::isfinite(value) || !std::isfinite(target)) {
            ++result.nonfinite_elements;
            ++result.mismatched_elements;
            continue;
        }
        const double error = std::abs(value - target);
        result.max_absolute_error = std::max(error, result.max_absolute_error.value_or(0.0));
        if (error > absolute_tolerance + relative_tolerance * std::abs(target)) {
            ++result.mismatched_elements;
        }
    }
    return result;
}

Result validate(ov::Core& core, const fs::path& bundle, Resolution resolution, const std::string& device) {
    Result result{resolution, device};
    try {
        const auto directory = bundle / resolution.name();
        const ov::Shape input_shape{1, 3, resolution.height, resolution.width};
        auto model = core.read_model(directory / "model.xml", directory / "model.bin");
        if (model->inputs().size() != 1 || model->outputs().size() != 1 ||
            model->input().get_element_type() != ov::element::f16 || model->input().get_shape() != input_shape ||
            model->output().get_element_type() != ov::element::f16 || model->output().get_shape() != output_shape) {
            throw std::runtime_error("Unexpected FP16 model shape or type in " + resolution.name() + ".");
        }
        auto input = read_fp16(directory / "input.fp16", input_shape);
        auto reference = read_fp16(directory / "reference.fp16", output_shape);

        const auto compile_start = Clock::now();
        auto compiled = core.compile_model(model, device, ov::hint::performance_mode(ov::hint::PerformanceMode::LATENCY));
        result.compilation_ms = elapsed_ms(compile_start);
        result.execution_devices = compiled.get_property(ov::execution_devices);
        const auto is_requested_device = [&](const std::string& name) {
            return name == device || name.rfind(device + ".", 0) == 0;
        };
        if (result.execution_devices.empty() ||
            !std::all_of(result.execution_devices.begin(), result.execution_devices.end(), is_requested_device)) {
            throw std::runtime_error("Compiled model did not report only the requested execution device family.");
        }
        result.full_device_name = core.get_property(result.execution_devices.front(), ov::device::full_name);

        auto request = compiled.create_infer_request();
        request.set_input_tensor(input);
        const auto inference_start = Clock::now();
        request.infer();
        result.first_inference_ms = elapsed_ms(inference_start);
        result.comparison = compare(request.get_output_tensor(), reference);
    } catch (const std::exception& error) {
        result.error = error.what();
    }
    return result;
}

void json_string(std::ostream& out, const std::string& value) {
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

void json_number(std::ostream& out, std::optional<double> value) {
    if (value) {
        out << *value;
    } else {
        out << "null";
    }
}

void write_case(std::ostream& out, const Result& result) {
    out << "    {\n      \"resolution\": ";
    json_string(out, result.resolution.name());
    out << ",\n      \"input_shape_nchw\": [1, 3, " << result.resolution.height << ", " << result.resolution.width
        << "],\n      \"device\": ";
    json_string(out, result.device);
    out << ",\n      \"full_device_name\": ";
    json_string(out, result.full_device_name);
    out << ",\n      \"execution_devices\": [";
    for (std::size_t i = 0; i < result.execution_devices.size(); ++i) {
        if (i != 0) {
            out << ", ";
        }
        json_string(out, result.execution_devices[i]);
    }
    out << "],\n      \"compilation_ms\": ";
    json_number(out, result.compilation_ms);
    out << ",\n      \"first_inference_ms\": ";
    json_number(out, result.first_inference_ms);
    out << ",\n      \"status\": ";
    json_string(out, result.passed() ? "passed" : result.error.empty() ? "failed" : "error");
    if (result.comparison) {
        const auto& comparison = *result.comparison;
        out << ",\n      \"output_elements\": " << comparison.elements
            << ",\n      \"mismatched_elements\": " << comparison.mismatched_elements
            << ",\n      \"nonfinite_elements\": " << comparison.nonfinite_elements
            << ",\n      \"max_absolute_error\": ";
        json_number(out, comparison.max_absolute_error);
    }
    if (!result.error.empty()) {
        out << ",\n      \"error\": ";
        json_string(out, result.error);
    }
    out << "\n    }";
}

void print_case(const Result& result) {
    std::cout << result.resolution.name() << ' ' << result.device;
    for (const auto& device : result.execution_devices) {
        std::cout << ' ' << device;
    }
    std::cout << (result.passed() ? " passed" : " failed");
    if (result.compilation_ms) {
        std::cout << " | compilation " << *result.compilation_ms << " ms";
    }
    if (result.first_inference_ms) {
        std::cout << " | first inference " << *result.first_inference_ms << " ms";
    }
    if (result.comparison) {
        std::cout << " | " << result.comparison->mismatched_elements << '/' << result.comparison->elements
                  << " outside tolerance";
        if (result.comparison->max_absolute_error) {
            std::cout << " | max absolute error " << *result.comparison->max_absolute_error;
        }
    }
    if (!result.error.empty()) {
        std::cout << " | " << result.error;
    }
    std::cout << '\n';
}

std::string utc_timestamp(const char* format, std::chrono::system_clock::time_point now) {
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

void save_result(const fs::path& path, const std::string& contents) {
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

}  // namespace

int main() {
    try {
        const std::uint16_t one = 1;
        if (*reinterpret_cast<const unsigned char*>(&one) != 1) {
            throw std::runtime_error("The raw FP16 fixtures require a little-endian host.");
        }
        const auto start = std::chrono::system_clock::now();
        const fs::path bundle = "artifacts/benchmark_model";
        const fs::path output_directory = "results";
        ov::Core core;
        std::ostringstream json;
        json << std::setprecision(std::numeric_limits<double>::max_digits10)
             << "{\n  \"started_at_utc\": ";
        json_string(json, utc_timestamp("%Y-%m-%dT%H:%M:%S", start));
        json << ",\n  \"openvino\": ";
        json_string(json, ov::get_openvino_version().buildNumber);
        json << ",\n  \"model\": \"synthetic_fp16_cnn\",\n  \"element_type\": \"FP16\","
             << "\n  \"performance_hint\": \"LATENCY\",\n  \"output_shape_nc\": [1, 48],"
             << "\n  \"atol\": " << absolute_tolerance << ",\n  \"rtol\": " << relative_tolerance
             << ",\n  \"cases\": [\n";
        std::cout << std::setprecision(6);
        bool all_passed = true;
        const char* separator = "";
        for (const auto resolution : resolutions) {
            for (const auto* device : {"GPU", "NPU"}) {
                const auto result = validate(core, bundle, resolution, device);
                print_case(result);
                json << separator;
                write_case(json, result);
                separator = ",\n";
                all_passed = all_passed && result.passed();
            }
        }
        json << "\n  ]\n}\n";

        fs::create_directories(output_directory);
        const auto name = "native_validation_" + utc_timestamp("%Y%m%dT%H%M%S", start) + ".json";
        const auto path = output_directory / name;
        save_result(path, json.str());
        std::cout << "Saved: " << path.generic_string() << '\n';
        return all_passed ? 0 : 1;
    } catch (const std::exception& error) {
        std::cerr << "Native validation failed: " << error.what() << '\n';
        return 1;
    }
}
