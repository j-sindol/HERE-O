package com.hereo.backend.common.exception

class BusinessException(
    val errorCode: ErrorCode,
    message: String? = null,
    val details: Map<String, Any?> = emptyMap(),
    cause: Throwable? = null,
) : RuntimeException(message ?: errorCode.defaultMessage, cause)
