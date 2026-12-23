cmake_minimum_required(VERSION 3.22)
project(GeneratedHeader C)
find_package(Python3 REQUIRED COMPONENTS Interpreter)
set(GEN_DIR "${CMAKE_CURRENT_BINARY_DIR}/generated")
add_custom_command(
  OUTPUT "${GEN_DIR}/stamp"
  COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/generate.py" "${GEN_DIR}"
  DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/generate.py"
  VERBATIM)
add_custom_target(generate_header DEPENDS "${GEN_DIR}/stamp")
add_executable(demo main.c)
add_dependencies(demo generate_header)
target_include_directories(demo PRIVATE "${GEN_DIR}")
