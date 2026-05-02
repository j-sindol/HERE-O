package com.hereo.backend.incident.exception

import com.hereo.backend.common.exception.ErrorCode
import org.springframework.http.HttpStatus

enum class IncidentErrorCode(
    override val httpStatus: HttpStatus,
    override val defaultMessage: String,
) : ErrorCode {
    INCIDENT_NOT_FOUND(HttpStatus.NOT_FOUND, "해당 이벤트가 존재하지 않습니다."),
    INCIDENT_ALREADY_CLOSED(HttpStatus.CONFLICT, "이미 종료된 이벤트입니다."),
    ACTIVE_INCIDENT_EXISTS(HttpStatus.CONFLICT, "해당 건물에 진행 중인 이벤트가 이미 존재합니다."),
    HOME_NOT_FOUND(HttpStatus.NOT_FOUND, "해당 세대가 존재하지 않습니다."),
    ;

    override val code: String get() = name
}
