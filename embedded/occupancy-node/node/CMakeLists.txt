cmake_minimum_required(VERSION 3.16)

# 컴포넌트 경로 설정
set(EXTRA_COMPONENT_DIRS
    "components"
    "../tx/components"
    "../rx/components"
    "../shared/components"
)

include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(occupancy-node)