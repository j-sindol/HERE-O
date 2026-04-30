package com.hereo.backend.common.exception

import com.hereo.backend.common.dto.ErrorResponse
import org.slf4j.LoggerFactory
import org.springframework.http.HttpStatus
import org.springframework.http.ResponseEntity
import org.springframework.http.converter.HttpMessageNotReadableException
import org.springframework.web.HttpRequestMethodNotSupportedException
import org.springframework.web.HttpMediaTypeNotSupportedException
import org.springframework.web.bind.MethodArgumentNotValidException
import org.springframework.web.bind.MissingServletRequestParameterException
import org.springframework.web.bind.annotation.ExceptionHandler
import org.springframework.web.bind.annotation.RestControllerAdvice
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException
import org.springframework.web.servlet.NoHandlerFoundException

@RestControllerAdvice
class GlobalExceptionHandler {

    private val log = LoggerFactory.getLogger(GlobalExceptionHandler::class.java)

    @ExceptionHandler(BusinessException::class)
    fun handleBusiness(e: BusinessException): ResponseEntity<ErrorResponse> {
        log.warn("BusinessException: code={}, message={}", e.errorCode.code, e.message)
        return build(e.errorCode, e.message, e.details)
    }

    @ExceptionHandler(MethodArgumentNotValidException::class)
    fun handleValidation(e: MethodArgumentNotValidException): ResponseEntity<ErrorResponse> {
        val fieldErrors = e.bindingResult.fieldErrors.associate { it.field to (it.defaultMessage ?: "invalid") }
        return build(CommonErrorCode.VALIDATION_FAILED, details = mapOf("fields" to fieldErrors))
    }

    @ExceptionHandler(MissingServletRequestParameterException::class)
    fun handleMissingParam(e: MissingServletRequestParameterException): ResponseEntity<ErrorResponse> =
        build(CommonErrorCode.INVALID_REQUEST, "필수 파라미터가 누락되었습니다: ${e.parameterName}")

    @ExceptionHandler(MethodArgumentTypeMismatchException::class)
    fun handleTypeMismatch(e: MethodArgumentTypeMismatchException): ResponseEntity<ErrorResponse> =
        build(CommonErrorCode.INVALID_REQUEST, "파라미터 타입이 올바르지 않습니다: ${e.name}")

    @ExceptionHandler(HttpMessageNotReadableException::class)
    fun handleNotReadable(e: HttpMessageNotReadableException): ResponseEntity<ErrorResponse> =
        build(CommonErrorCode.MALFORMED_JSON)

    @ExceptionHandler(HttpRequestMethodNotSupportedException::class)
    fun handleMethodNotAllowed(e: HttpRequestMethodNotSupportedException): ResponseEntity<ErrorResponse> =
        build(CommonErrorCode.METHOD_NOT_ALLOWED)

    @ExceptionHandler(HttpMediaTypeNotSupportedException::class)
    fun handleMediaTypeNotSupported(e: HttpMediaTypeNotSupportedException): ResponseEntity<ErrorResponse> =
        build(CommonErrorCode.UNSUPPORTED_MEDIA_TYPE)

    @ExceptionHandler(NoHandlerFoundException::class)
    fun handleNoHandler(e: NoHandlerFoundException): ResponseEntity<ErrorResponse> =
        build(CommonErrorCode.NOT_FOUND)

    @ExceptionHandler(Exception::class)
    fun handleUnexpected(e: Exception): ResponseEntity<ErrorResponse> {
        log.error("Unhandled exception", e)
        return build(CommonErrorCode.INTERNAL_SERVER_ERROR)
    }

    private fun build(
        errorCode: ErrorCode,
        message: String? = null,
        details: Map<String, Any?> = emptyMap(),
    ): ResponseEntity<ErrorResponse> = ResponseEntity
        .status(errorCode.httpStatus)
        .body(ErrorResponse.of(errorCode.code, message ?: errorCode.defaultMessage, details))
}
