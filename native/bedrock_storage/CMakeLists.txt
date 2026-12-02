cmake_minimum_required(VERSION 3.18)
project(voxel_bedrock_storage LANGUAGES C CXX)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_WINDOWS_EXPORT_ALL_SYMBOLS ON)
set(CMAKE_POLICY_VERSION_MINIMUM 3.5)
set(ZLIB_BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
add_subdirectory(vendor/zlib EXCLUDE_FROM_ALL)
set(LEVELDB_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/vendor/leveldb")
set(SOURCES
  "${LEVELDB_ROOT}/db/builder.cc"
  "${LEVELDB_ROOT}/db/c.cc"
  "${LEVELDB_ROOT}/db/db_impl.cc"
  "${LEVELDB_ROOT}/db/db_iter.cc"
  "${LEVELDB_ROOT}/db/dbformat.cc"
  "${LEVELDB_ROOT}/db/filename.cc"
  "${LEVELDB_ROOT}/db/log_reader.cc"
  "${LEVELDB_ROOT}/db/log_writer.cc"
  "${LEVELDB_ROOT}/db/memtable.cc"
  "${LEVELDB_ROOT}/db/repair.cc"
  "${LEVELDB_ROOT}/db/table_cache.cc"
  "${LEVELDB_ROOT}/db/version_edit.cc"
  "${LEVELDB_ROOT}/db/version_set.cc"
  "${LEVELDB_ROOT}/db/write_batch.cc"
  "${LEVELDB_ROOT}/table/block.cc"
  "${LEVELDB_ROOT}/table/block_builder.cc"
  "${LEVELDB_ROOT}/table/filter_block.cc"
  "${LEVELDB_ROOT}/table/format.cc"
  "${LEVELDB_ROOT}/table/iterator.cc"
  "${LEVELDB_ROOT}/table/merger.cc"
  "${LEVELDB_ROOT}/table/table.cc"
  "${LEVELDB_ROOT}/table/table_builder.cc"
  "${LEVELDB_ROOT}/table/two_level_iterator.cc"
  "${LEVELDB_ROOT}/util/arena.cc"
  "${LEVELDB_ROOT}/util/bloom.cc"
  "${LEVELDB_ROOT}/util/cache.cc"
  "${LEVELDB_ROOT}/util/coding.cc"
  "${LEVELDB_ROOT}/util/comparator.cc"
  "${LEVELDB_ROOT}/util/crc32c.cc"
  "${LEVELDB_ROOT}/util/env.cc"
  "${LEVELDB_ROOT}/util/filter_policy.cc"
  "${LEVELDB_ROOT}/util/hash.cc"
  "${LEVELDB_ROOT}/util/histogram.cc"
  "${LEVELDB_ROOT}/util/logging.cc"
  "${LEVELDB_ROOT}/util/options.cc"
  "${LEVELDB_ROOT}/util/status.cc"
  "${LEVELDB_ROOT}/db/zlib_compressor.cc"
  "${LEVELDB_ROOT}/db/zstd_compressor.cc"
  "${LEVELDB_ROOT}/port/port_posix_sse.cc")
if(WIN32)
  list(APPEND SOURCES "${LEVELDB_ROOT}/port/port_win.cc" "${LEVELDB_ROOT}/util/env_win.cc" "${LEVELDB_ROOT}/util/win_logger.cc")
else()
  list(APPEND SOURCES "${LEVELDB_ROOT}/port/port_posix.cc" "${LEVELDB_ROOT}/util/env_posix.cc")
endif()
add_library(voxel_leveldb SHARED ${SOURCES})
target_include_directories(voxel_leveldb PRIVATE "${LEVELDB_ROOT}" "${LEVELDB_ROOT}/include" "${CMAKE_CURRENT_SOURCE_DIR}/vendor/zlib" "${CMAKE_CURRENT_BINARY_DIR}/vendor/zlib")
target_link_libraries(voxel_leveldb PRIVATE zlibstatic)
if(WIN32)
  target_compile_definitions(voxel_leveldb PRIVATE LEVELDB_PLATFORM_WINDOWS "DLLX=__declspec(dllexport)" NOMINMAX)
else()
  find_package(Threads REQUIRED)
  target_link_libraries(voxel_leveldb PRIVATE Threads::Threads)
  target_compile_definitions(voxel_leveldb PRIVATE LEVELDB_PLATFORM_POSIX "DLLX=")
  if(APPLE)
    target_compile_definitions(voxel_leveldb PRIVATE OS_MACOSX)
  endif()
endif()
install(TARGETS voxel_leveldb RUNTIME DESTINATION voxel_mapper_bedrock_storage LIBRARY DESTINATION voxel_mapper_bedrock_storage)
install(FILES vendor/leveldb/LICENSE DESTINATION voxel_mapper_bedrock_storage RENAME LEVELDB-LICENSE.txt)
install(FILES vendor/zlib/LICENSE DESTINATION voxel_mapper_bedrock_storage RENAME ZLIB-LICENSE.txt)
