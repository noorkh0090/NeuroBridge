cmake_minimum_required(VERSION 3.26)
project(neurobridge_native_validation LANGUAGES CXX)

option(NEUROBRIDGE_CAPTURE_ONLY "Configure only the Windows capture experiment" OFF)
if(WIN32)
    add_executable(native_window_capture window_capture.cpp)
    target_compile_features(native_window_capture PRIVATE cxx_std_17)
    target_compile_definitions(native_window_capture PRIVATE NOMINMAX WIN32_LEAN_AND_MEAN)
    if(MSVC)
        # The SDK's C++17 projection includes the deprecated coroutine header.
        target_compile_definitions(native_window_capture PRIVATE _SILENCE_EXPERIMENTAL_COROUTINE_DEPRECATION_WARNINGS)
    endif()
    target_link_libraries(native_window_capture PRIVATE d3d11 dxgi windowsapp user32 gdi32 pdh psapi)
    add_executable(native_window_present window_present.cpp)
    target_compile_features(native_window_present PRIVATE cxx_std_17)
    target_compile_definitions(native_window_present PRIVATE NOMINMAX WIN32_LEAN_AND_MEAN)
    target_link_libraries(native_window_present PRIVATE d3d11 dxgi user32 psapi)
    if(MSVC)
        target_compile_options(native_window_capture PRIVATE /EHsc)
        target_compile_options(native_window_present PRIVATE /EHsc)
    endif()
endif()
if(NEUROBRIDGE_CAPTURE_ONLY)
    return()
endif()

find_package(OpenVINO REQUIRED COMPONENTS Runtime)
find_package(Threads REQUIRED)

set(manifest "${CMAKE_CURRENT_SOURCE_DIR}/../../../artifacts/benchmark_model/manifest.json")
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${manifest}")
file(READ "${manifest}" manifest_json)
string(JSON absolute_tolerance GET "${manifest_json}" validation atol)
string(JSON relative_tolerance GET "${manifest_json}" validation rtol)
file(CONFIGURE OUTPUT manifest_tolerances.hpp CONTENT [=[
#pragma once
inline constexpr double absolute_tolerance = @absolute_tolerance@;
inline constexpr double relative_tolerance = @relative_tolerance@;
]=] @ONLY)

add_executable(native_inference_validation main.cpp)
target_compile_features(native_inference_validation PRIVATE cxx_std_17)
target_include_directories(native_inference_validation PRIVATE "${CMAKE_CURRENT_BINARY_DIR}")
target_link_libraries(native_inference_validation PRIVATE openvino::runtime)

add_executable(native_parallel_benchmark parallel_benchmark.cpp)
target_compile_features(native_parallel_benchmark PRIVATE cxx_std_17)
target_link_libraries(native_parallel_benchmark PRIVATE openvino::runtime Threads::Threads)
target_compile_definitions(native_parallel_benchmark PRIVATE NEUROBRIDGE_BUILD_TYPE="$<CONFIG>")

if(WIN32)
    add_executable(native_interop_probe interop_probe.cpp)
    target_compile_features(native_interop_probe PRIVATE cxx_std_17)
    target_compile_definitions(native_interop_probe PRIVATE NOMINMAX WIN32_LEAN_AND_MEAN)
    target_link_libraries(native_interop_probe PRIVATE openvino::runtime d3d12 dxgi)
endif()
