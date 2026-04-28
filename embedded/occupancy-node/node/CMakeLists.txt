cmake_minimum_required(VERSION 3.16)

# Reuse tx/rx components directly without copying.
# node-sync from tx/ and wifi-frame-sync from rx/ have different names, so no conflict.
set(EXTRA_COMPONENT_DIRS
    "components"
    "../tx/components"
    "../rx/components"
    "../shared/components"
)

include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(occupancy-node)
