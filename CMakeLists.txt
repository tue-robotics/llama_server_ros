cmake_minimum_required(VERSION 3.24 FATAL_ERROR)

project(llama_server_ros)

find_package(catkin REQUIRED)

# The package version is the llama.cpp release it builds
catkin_package_xml()
catkin_python_setup()

# -------------- llama.cpp release, checked by the SHA256 of its source archive ------------------#
set(LLAMA_CPP_VERSION ${${PROJECT_NAME}_VERSION})
set(LLAMA_CPP_URL "https://github.com/ggml-org/llama.cpp/archive/refs/tags/v${LLAMA_CPP_VERSION}.tar.gz")
set(LLAMA_CPP_SHA256 "370603b8d973f4c02cd68ff2b815859c0f71878a57075cf2758015ceb7fc7990")

# -------------- CUDA: optional, as in yolo_onnx_ros and sam_onnx_ros ------------------#
option(${PROJECT_NAME}_CUDA_ENABLED "Build llama.cpp with CUDA when the CUDA toolkit is available" ON)
# The GPUs to compile for: native is the GPU of the machine that builds, which is the machine that runs it
set(${PROJECT_NAME}_CUDA_ARCHITECTURES "native" CACHE STRING "CUDA architectures for llama.cpp, e.g. native or 86;89")
# Without a GPU answering (CI's CUDA image on GitHub, a container without GPUs, a broken driver), native cannot be
# used. Then only the GPU types we use are compiled, to keep CI fast: 8.6 (the RTX 3050 Laptop GPUs of our development
# laptops) and 8.9 (HERO2's RTX 4090 Laptop GPU). llama.cpp's own default would cover every NVIDIA GPU but compiles for
# about ten architectures, several times slower. Add the compute capability of any other GPU that is to run this build
# (https://developer.nvidia.com/cuda-gpus), or set llama_server_ros_CUDA_ARCHITECTURES for that machine.
set(_architectures_without_gpu "86;89")

find_package(CUDAToolkit QUIET)

if(${PROJECT_NAME}_CUDA_ENABLED AND CUDAToolkit_FOUND)
  set(_architectures "${${PROJECT_NAME}_CUDA_ARCHITECTURES}")
  if(_architectures STREQUAL "native")
    execute_process(COMMAND nvidia-smi -L RESULT_VARIABLE _gpu_result OUTPUT_QUIET ERROR_QUIET TIMEOUT 10)
    if(NOT _gpu_result EQUAL 0)
      message(STATUS "No GPU answers (nvidia-smi), building CUDA for ${_architectures_without_gpu}")
      set(_architectures "${_architectures_without_gpu}")
    endif()
  endif()
  message(STATUS "Building llama.cpp with CUDA ${CUDAToolkit_VERSION} for ${_architectures}")
  # A list (86;89) would be split into separate arguments: pass it with another separator (LIST_SEPARATOR below)
  string(REPLACE ";" "|" _architectures "${_architectures}")
  set(_cuda_args
    -DGGML_CUDA=ON -DCMAKE_CUDA_COMPILER=${CUDAToolkit_NVCC_EXECUTABLE} -DCMAKE_CUDA_ARCHITECTURES=${_architectures})
else()
  if(${PROJECT_NAME}_CUDA_ENABLED)
    message(STATUS "CUDA toolkit not found, building llama.cpp for the CPU only (slow)")
  endif()
  set(_cuda_args -DGGML_CUDA=OFF)
endif()

# -------------- Models: which ones this machine downloads ------------------#
# -DLLAMA_SERVER_ROS_MODELS=... (for this configure), else the environment variable of the same name (set by the
# machine's tue-env target, e.g. hero2), else none in tue-env's CI (CI=true), else the small development model. Names of
# cmake/models.cmake, separated by ; , or spaces; an empty list downloads nothing.
# After changing it: tue-make --force-cmake llama_server_ros
#catkin_lint: ignore env_var
if(DEFINED LLAMA_SERVER_ROS_MODELS)
  set(_models "${LLAMA_SERVER_ROS_MODELS}")
  # A -D applies to this configure only; otherwise it would stay in the cache and hide the environment variable
  unset(LLAMA_SERVER_ROS_MODELS CACHE)
elseif(DEFINED ENV{LLAMA_SERVER_ROS_MODELS})
  set(_models "$ENV{LLAMA_SERVER_ROS_MODELS}")
elseif("$ENV{CI}" STREQUAL "true")
  set(_models "")  # tue-env's CI: the tests need no model
else()
  set(_models "qwen3.5-0.8b")
endif()
#catkin_lint: report env_var
string(REGEX REPLACE "[ ,]+" ";" _models "${_models}")
list(REMOVE_ITEM _models "")

include(cmake/models.cmake)

# ------------------------------------------------------------------------------------------------
#                                        CATKIN EXPORT
# ------------------------------------------------------------------------------------------------

catkin_package()

# ------------------------------------------------------------------------------------------------
#                                           BUILD
# ------------------------------------------------------------------------------------------------

# llama-server, as one static program in this package's lib folder (rosrun llama_server_ros llama-server)
include(ProcessorCount)
processorcount(_jobs)
if(_jobs EQUAL 0)
  set(_jobs 1)
endif()

set(EP_NAME "EP_${PROJECT_NAME}")
set(LLAMA_SERVER_BINARY "${CATKIN_DEVEL_PREFIX}/${CATKIN_PACKAGE_BIN_DESTINATION}/llama-server")

include(ExternalProject)
externalproject_add(${EP_NAME}
  URL ${LLAMA_CPP_URL}
  LIST_SEPARATOR |
  URL_HASH SHA256=${LLAMA_CPP_SHA256}
  DOWNLOAD_NO_PROGRESS ON
  CMAKE_ARGS
    -DCMAKE_BUILD_TYPE=Release
    -DBUILD_SHARED_LIBS=OFF
    # ggml's own thread pool instead of OpenMP: a static llama-server does not link libgomp (undefined GOMP_*), and
    # with every layer on the GPU the CPU threads hardly matter
    -DGGML_OPENMP=OFF
    ${_cuda_args}
    -DLLAMA_BUILD_COMMON=ON
    -DLLAMA_BUILD_TOOLS=ON
    -DLLAMA_BUILD_SERVER=ON
    -DLLAMA_BUILD_TESTS=OFF
    -DLLAMA_BUILD_EXAMPLES=OFF
    -DLLAMA_BUILD_APP=OFF
    # No chat web page, and nothing downloaded while building: the server only serves the API
    -DLLAMA_BUILD_UI=OFF
    -DLLAMA_USE_PREBUILT_UI=OFF
    # The models are downloaded by this package, not by the server
    -DLLAMA_OPENSSL=OFF
  BUILD_COMMAND ${CMAKE_COMMAND} --build <BINARY_DIR> --target llama-server --parallel ${_jobs}
  INSTALL_COMMAND ${CMAKE_COMMAND} -E copy_if_different <BINARY_DIR>/bin/llama-server ${LLAMA_SERVER_BINARY}
  BUILD_BYPRODUCTS ${LLAMA_SERVER_BINARY}
  LOG_CONFIGURE ON
  LOG_BUILD ON
  LOG_OUTPUT_ON_FAILURE ON
)

# The models of this machine, downloaded once into resources/<name>/ (model.gguf, mmproj.gguf)
set(LLAMA_SERVER_ROS_RESOURCES "${CMAKE_CURRENT_BINARY_DIR}/resources")
foreach(_model ${_models})
  llama_server_ros_download_model(${_model} ${LLAMA_SERVER_ROS_RESOURCES})
endforeach()

# The catalogue for the launcher, so it can tell which models exist and how to download one
set(_catalogue_text "")
foreach(_model ${LLAMA_SERVER_ROS_CATALOGUE})
  string(APPEND _catalogue_text
    "${_model} ${LLAMA_SERVER_ROS_MODEL_${_model}_REPOSITORY} ${LLAMA_SERVER_ROS_MODEL_${_model}_MODEL}\n")
endforeach()
file(WRITE ${LLAMA_SERVER_ROS_RESOURCES}/catalogue.txt "${_catalogue_text}")

# ------------------------------------------------------------------------------------------------
#                                           INSTALL
# ------------------------------------------------------------------------------------------------

# The binary and the models exist once the build has run
#catkin_lint: ignore_once external_file
install(PROGRAMS ${LLAMA_SERVER_BINARY} DESTINATION ${CATKIN_PACKAGE_BIN_DESTINATION})

catkin_install_python(
  PROGRAMS
    scripts/check_model_server
    scripts/start_llama_server
  DESTINATION ${CATKIN_PACKAGE_BIN_DESTINATION}
)

#catkin_lint: ignore_once missing_directory
install(DIRECTORY ${LLAMA_SERVER_ROS_RESOURCES} DESTINATION ${CATKIN_PACKAGE_SHARE_DESTINATION})

# ------------------------------------------------------------------------------------------------
#                                           Testing
# ------------------------------------------------------------------------------------------------
if(CATKIN_ENABLE_TESTING)
  catkin_add_nosetests(test)

  find_package(catkin_lint_cmake REQUIRED)
  catkin_add_catkin_lint_test("-W2 --ignore UNDEFINED_TARGET")
endif()
