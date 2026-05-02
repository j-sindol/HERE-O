package com.hereo.backend.baseline.exception

import com.hereo.backend.common.exception.ErrorCode
import org.springframework.http.HttpStatus

enum class BaselineErrorCode(
    override val httpStatus: HttpStatus,
    override val defaultMessage: String,
) : ErrorCode {
    BASELINE_NOT_FOUND(HttpStatus.NOT_FOUND, "활성 baseline이 존재하지 않습니다."),
    HOME_NOT_FOUND(HttpStatus.NOT_FOUND, "해당 세대가 존재하지 않습니다."),
    ;

    override val code: String get() = name
}
