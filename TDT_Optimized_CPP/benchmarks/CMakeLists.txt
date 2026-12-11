add_executable(tdt_bench tdt_bench.cpp)
target_link_libraries(tdt_bench PRIVATE tdt tdt_build_flags)

add_executable(tdt_microbench microbench.cpp)
target_link_libraries(tdt_microbench PRIVATE tdt tdt_build_flags)
target_include_directories(tdt_microbench PRIVATE ${PROJECT_SOURCE_DIR}/src)
