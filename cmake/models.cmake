# The catalogue: every model llama_server_ros knows, with a name, and on Hugging Face the repository, the revision
# (commit) and the files of the model (GGUF, Q4_K_M) and of its vision projector (GGUF, F16), each with its SHA256.
#
# Being in the catalogue downloads nothing. A machine downloads only the models named in its list
# (LLAMA_SERVER_ROS_MODELS, see CMakeLists.txt; default qwen3.5-0.8b), once: a file that is there with the right SHA256
# is not downloaded again. The files land in resources/<name>/model.gguf and mmproj.gguf.
#
# To add a model: find the repository's revision and the files' SHA256 with
#   curl -s https://huggingface.co/api/models/<repository>                 # "sha" is the revision
#   curl -s https://huggingface.co/api/models/<repository>/tree/<revision>  # "lfs.oid" of a file is its SHA256
# and add a llama_server_ros_add_to_catalogue() call below.

set(LLAMA_SERVER_ROS_CATALOGUE "")

# Adds a model to the catalogue; downloads nothing.
#catkin_lint: ignore_once literal_project_name
#
# Example:
#   llama_server_ros_add_to_catalogue(qwen3.5-0.8b
#     REPOSITORY unsloth/Qwen3.5-0.8B-GGUF REVISION 6ab4614...
#     MODEL Qwen3.5-0.8B-Q4_K_M.gguf MODEL_SHA256 bd25878...
#     MMPROJ mmproj-F16.gguf MMPROJ_SHA256 56e4c6c...)
function(llama_server_ros_add_to_catalogue name)
  cmake_parse_arguments(ARG "" "REPOSITORY;REVISION;MODEL;MODEL_SHA256;MMPROJ;MMPROJ_SHA256;LICENSE" "" ${ARGN})
  foreach(key REPOSITORY REVISION MODEL MODEL_SHA256 MMPROJ MMPROJ_SHA256 LICENSE)
    if(NOT ARG_${key})
      message(FATAL_ERROR "${PROJECT_NAME} model ${name}: ${key} is missing")
    endif()
    set(LLAMA_SERVER_ROS_MODEL_${name}_${key} "${ARG_${key}}" PARENT_SCOPE)
  endforeach()
  set(_catalogue ${LLAMA_SERVER_ROS_CATALOGUE})
  list(APPEND _catalogue ${name})
  set(LLAMA_SERVER_ROS_CATALOGUE ${_catalogue} PARENT_SCOPE)
endfunction()

# Downloads a model of the catalogue into <resources>/<name>/, once. A file is downloaded to <file>.part and renamed
# when its SHA256 is right, so an interrupted download never leaves a broken file under the name the launcher uses.
#catkin_lint: ignore_once literal_project_name
#
# Example: llama_server_ros_download_model(qwen3.5-0.8b ${CMAKE_CURRENT_BINARY_DIR}/resources)
#   -> resources/qwen3.5-0.8b/model.gguf and resources/qwen3.5-0.8b/mmproj.gguf
function(llama_server_ros_download_model name resources)
  if(NOT name IN_LIST LLAMA_SERVER_ROS_CATALOGUE)
    string(REPLACE ";" ", " _known "${LLAMA_SERVER_ROS_CATALOGUE}")
    message(FATAL_ERROR "${PROJECT_NAME}: unknown model '${name}' in LLAMA_SERVER_ROS_MODELS; known are ${_known}")
  endif()
  set(_base "https://huggingface.co/${LLAMA_SERVER_ROS_MODEL_${name}_REPOSITORY}/resolve/${LLAMA_SERVER_ROS_MODEL_${name}_REVISION}")
  foreach(part MODEL MMPROJ)
    string(TOLOWER ${part} _file)
    set(_target "${resources}/${name}/${_file}.gguf")
    set(_sha256 "${LLAMA_SERVER_ROS_MODEL_${name}_${part}_SHA256}")
    if(EXISTS "${_target}")
      file(SHA256 "${_target}" _found)
      if(_found STREQUAL _sha256)
        continue()  # downloaded before
      endif()
      file(REMOVE "${_target}")
    endif()
    message(STATUS "${PROJECT_NAME}: downloading ${name}: ${LLAMA_SERVER_ROS_MODEL_${name}_${part}}")
    file(
      DOWNLOAD "${_base}/${LLAMA_SERVER_ROS_MODEL_${name}_${part}}" "${_target}.part"
      STATUS _status
      SHOW_PROGRESS
    )
    # Checked here, not with EXPECTED_HASH: CMake goes on after that error, and the rename below would keep a bad file
    list(GET _status 0 _code)
    if(EXISTS "${_target}.part")
      file(SHA256 "${_target}.part" _found)
    else()
      set(_found "")
    endif()
    if(NOT _code EQUAL 0 OR NOT _found STREQUAL _sha256)
      file(REMOVE "${_target}.part")
      message(FATAL_ERROR "${PROJECT_NAME}: downloading ${name} failed (${_status}; SHA256 ${_found}, expected ${_sha256})")
    endif()
    file(RENAME "${_target}.part" "${_target}")
  endforeach()
endfunction()

# The small model for development machines (4 GB GPU) and the default
llama_server_ros_add_to_catalogue(qwen3.5-0.8b
  REPOSITORY unsloth/Qwen3.5-0.8B-GGUF
  REVISION 6ab461498e2023f6e3c1baea90a8f0fe38ab64d0
  MODEL Qwen3.5-0.8B-Q4_K_M.gguf
  MODEL_SHA256 bd258782e35f7f458f8aced1adc053e6e92e89bc735ba3be89d38a06121dc517
  MMPROJ mmproj-F16.gguf
  MMPROJ_SHA256 56e4c6cfe73b0c82e3e82bc518d7591997e61d81f723fc41a586f4fa69ea2453
  LICENSE apache-2.0
)

# The candidates for HERO2 (16 GB GPU), to be measured (LLM_PLANNING_DISCUSSION.md 5e, 36i)
llama_server_ros_add_to_catalogue(qwen3.5-4b
  REPOSITORY unsloth/Qwen3.5-4B-GGUF
  REVISION e87f176479d0855a907a41277aca2f8ee7a09523
  MODEL Qwen3.5-4B-Q4_K_M.gguf
  MODEL_SHA256 00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4
  MMPROJ mmproj-F16.gguf
  MMPROJ_SHA256 cd88edcf8d031894960bb0c9c5b9b7e1fea6ebee02b9f7ce925a00d12891f864
  LICENSE apache-2.0
)

llama_server_ros_add_to_catalogue(qwen3.5-9b
  REPOSITORY unsloth/Qwen3.5-9B-GGUF
  REVISION 3885219b6810b007914f3a7950a8d1b469d598a5
  MODEL Qwen3.5-9B-Q4_K_M.gguf
  MODEL_SHA256 03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8
  MMPROJ mmproj-F16.gguf
  MMPROJ_SHA256 f70dc3509053962b0d0d3ee8a7eacebf5d60aa560cad78254ae8698516ae029f
  LICENSE apache-2.0
)

llama_server_ros_add_to_catalogue(qwen3-vl-4b
  REPOSITORY Qwen/Qwen3-VL-4B-Instruct-GGUF
  REVISION 1cd86afb9a95c410a6038ab3b40d8b578c892266
  MODEL Qwen3VL-4B-Instruct-Q4_K_M.gguf
  MODEL_SHA256 66358cb18bb6b3b1b6675aa412c7a88ef01d228f481184d13668e5201c730a0a
  MMPROJ mmproj-Qwen3VL-4B-Instruct-F16.gguf
  MMPROJ_SHA256 256f3a43bd4205ffef48d6b92715e1e70b5b0e9aef06522584967513a9985331
  LICENSE apache-2.0
)

llama_server_ros_add_to_catalogue(gemma-4-e4b
  REPOSITORY unsloth/gemma-4-E4B-it-GGUF
  REVISION bfc15c382204943c3a8fff0c750b94ae2364d7a3
  MODEL gemma-4-E4B-it-Q4_K_M.gguf
  MODEL_SHA256 85a896a047553e842f25297ee5b031d64ff30147d9c4af17b1e4b394cd1fab87
  MMPROJ mmproj-F16.gguf
  MMPROJ_SHA256 ddf46c21d7078e95338cfc22306b19b276a29a5ad089023449dd54d4b6170a51
  LICENSE apache-2.0
)
