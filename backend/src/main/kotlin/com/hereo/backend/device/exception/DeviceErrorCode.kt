package com.hereo.backend.device.exception

import com.hereo.backend.common.exception.ErrorCode
import org.springframework.http.HttpStatus

enum class DeviceErrorCode(
    override val httpStatus: HttpStatus,
    override val defaultMessage: String,
) : ErrorCode {
    HOME_NOT_FOUND(HttpStatus.NOT_FOUND, "해당 세대가 존재하지 않습니다."),
    RPI_ALREADY_REGISTERED(HttpStatus.CONFLICT, "RPi가 이미 등록되어 있습니다."),
    RPI_NOT_FOUND(HttpStatus.NOT_FOUND, "해당 RPi가 존재하지 않습니다."),
    HOME_PLAN_NOT_MAPPED(HttpStatus.CONFLICT, "세대에 HOME 도면이 매핑되어 있어야 합니다."),
    DUPLICATE_ESP_NUM(HttpStatus.BAD_REQUEST, "ESP 번호가 중복되었습니다."),
    ESP_NODES_REQUIRED(HttpStatus.BAD_REQUEST, "ESP 노드가 1개 이상 있어야 합니다."),
    ESP_NODE_NOT_FOUND(HttpStatus.NOT_FOUND, "해당 ESP 노드가 존재하지 않습니다."),
    FIRE_SENSOR_ALREADY_REGISTERED(HttpStatus.CONFLICT, "화재경보기가 이미 등록되어 있습니다."),
    FIRE_SENSOR_NOT_FOUND(HttpStatus.NOT_FOUND, "해당 화재경보기가 존재하지 않습니다."),
    ;

    override val code: String get() = name
}
