package com.hereo.backend.common.dto

data class ErrorBody(
    val code: String,
    val message: String,
    val details: Map<String, Any?> = emptyMap(),
)

data class ErrorResponse(
    val error: ErrorBody,
) {
    companion object {
        fun of(code: String, message: String, details: Map<String, Any?> = emptyMap()): ErrorResponse =
            ErrorResponse(ErrorBody(code, message, details))
    }
}
