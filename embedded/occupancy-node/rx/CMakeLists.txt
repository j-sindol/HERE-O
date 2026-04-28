cmake_minimum_required(VERSION 3.16)

# shared/components를 외부 컴포넌트 경로로 등록 (tx/rx 공통 설정 공유)
set(EXTRA_COMPONENT_DIRS
    "../shared/components"
    "../tx/components"
    "../node/components"
)

include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(occupancy-rx)
