add_executable(tdt_tests test_tdt.cpp)
target_link_libraries(tdt_tests PRIVATE tdt tdt_build_flags)
add_test(NAME unit_and_roundtrip COMMAND tdt_tests)

# > 4 GiB file round trip. Needs ~9 GiB of free disk space in the build tree;
# run with:  ctest -L large   (excluded from the default `ctest` run)
add_executable(tdt_large_test test_large.cpp)
target_link_libraries(tdt_large_test PRIVATE tdt tdt_build_flags)
add_test(NAME large_file_over_4gib COMMAND tdt_large_test ${CMAKE_CURRENT_BINARY_DIR})
set_tests_properties(large_file_over_4gib PROPERTIES LABELS large TIMEOUT 3600)
if(NOT DEFINED ENV{TDT_RUN_LARGE_TESTS})
  set_tests_properties(large_file_over_4gib PROPERTIES DISABLED TRUE)
endif()

if(TDT_BUILD_TOOLS)
  add_test(NAME cli_roundtrip
           COMMAND ${CMAKE_COMMAND} -DTDT=$<TARGET_FILE:tdt_cli> -DWORK=${CMAKE_CURRENT_BINARY_DIR}
                   -P ${CMAKE_CURRENT_SOURCE_DIR}/cli_roundtrip.cmake)
endif()
