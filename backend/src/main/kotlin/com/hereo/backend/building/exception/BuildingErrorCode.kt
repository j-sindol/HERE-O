package com.hereo.backend.building.exception

import com.hereo.backend.common.exception.ErrorCode
import org.springframework.http.HttpStatus

enum class BuildingErrorCode(
    override val httpStatus: HttpStatus,
    override val defaultMessage: String,
) : ErrorCode {
    BUILDING_NOT_FOUND(HttpStatus.NOT_FOUND, "해당 건물이 존재하지 않습니다."),
    INVALID_FLOORS(HttpStatus.BAD_REQUEST, "층 정보가 올바르지 않습니다."),
    DUPLICATE_FLOOR_NUMBER(HttpStatus.BAD_REQUEST, "중복된 층 번호가 있습니다."),
    ;

    override val code: String get() = name
}
