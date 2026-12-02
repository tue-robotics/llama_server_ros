cmake_minimum_required(VERSION 3.24 FATAL_ERROR)
project(llama_server_ros)

find_package(catkin REQUIRED)

catkin_package()

if(CATKIN_ENABLE_TESTING)
  find_package(catkin_lint_cmake REQUIRED)
  catkin_add_catkin_lint_test("-W2")
endif()
