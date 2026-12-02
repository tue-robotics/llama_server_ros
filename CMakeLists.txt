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

# -------------- CUDA: the GPU of the machine that builds, which is the machine that runs it ------------------#
set(LLAMA_SERVER_ROS_CUDA_ARCHITECTURES "native" CACHE STRING "CUDA architectures for llama.cpp, e.g. native or 86;89")

include(CheckLanguage)
check_language(CUDA)
if(CMAKE_CUDA_COMPILER)
  message(STATUS "llama_server_ros: building llama.cpp with CUDA (${LLAMA_SERVER_ROS_CUDA_ARCHITECTURES})")
  set(_cuda_args -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=${LLAMA_SERVER_ROS_CUDA_ARCHITECTURES})
else()
  message(WARNING "llama_server_ros: no CUDA compiler found, building llama.cpp for the CPU only (slow). "
                  "Put /usr/local/cuda/bin on the PATH (the machine's tue-env target does, e.g. hero2) and rebuild "
                  "with tue-make --force-cmake llama_server_ros.")
  set(_cuda_args -DGGML_CUDA=OFF)
endif()

# -------------- Models: which ones this machine downloads ------------------#
# -DLLAMA_SERVER_ROS_MODELS=..., else the environment variable of the same name (set by the machine's tue-env target,
# e.g. hero2), else the small development model. Names of cmake/models.cmake, separated by ; , or spaces; an empty list
# downloads nothing. After changing it: tue-make --force-cmake llama_server_ros
#catkin_lint: ignore env_var
if(DEFINED LLAMA_SERVER_ROS_MODELS)
  set(_models "${LLAMA_SERVER_ROS_MODELS}")
elseif(DEFINED ENV{LLAMA_SERVER_ROS_MODELS})
  set(_models "$ENV{LLAMA_SERVER_ROS_MODELS}")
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
  string(APPEND _catalogue_text "${_model} ${LLAMA_SERVER_ROS_MODEL_${_model}_REPOSITORY} ${LLAMA_SERVER_ROS_MODEL_${_model}_MODEL}\n")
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
