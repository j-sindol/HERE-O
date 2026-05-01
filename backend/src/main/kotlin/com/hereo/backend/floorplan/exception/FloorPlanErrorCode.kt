package com.hereo.backend.floorplan.exception

import com.hereo.backend.common.exception.ErrorCode
import org.springframework.http.HttpStatus

enum class FloorPlanErrorCode(
    override val httpStatus: HttpStatus,
    override val defaultMessage: String,
) : ErrorCode {
    FLOOR_PLAN_NOT_FOUND(HttpStatus.NOT_FOUND, "해당 도면이 존재하지 않습니다."),
    INVALID_FLOOR_PLAN_CATEGORY(HttpStatus.BAD_REQUEST, "도면 카테고리가 요청과 일치하지 않습니다."),
    FLOOR_PLAN_BUILDING_MISMATCH(HttpStatus.BAD_REQUEST, "해당 도면은 이 건물의 도면이 아닙니다."),
    FLOOR_NOT_FOUND(HttpStatus.NOT_FOUND, "해당 층이 존재하지 않습니다."),
    HOME_NOT_FOUND(HttpStatus.NOT_FOUND, "해당 세대가 존재하지 않습니다."),
    ;

    override val code: String get() = name
}
