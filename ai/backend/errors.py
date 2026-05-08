from fastapi import FastAPI
from fastapi.responses import JSONResponse

from ml.datasets.schema_output import InferenceError


class InferenceException(Exception):
    """`InferenceError` DTO를 raise 가능하게 감싸는 도메인 예외 wrapper.

    `InferenceError`는 Pydantic BaseModel이라 직접 raise 불가 → 본 wrapper로 흐름.
    """

    def __init__(self, error: InferenceError) -> None:
        self.error = error
        super().__init__(error.error_message)


def register_exception_handlers(app: FastAPI) -> None:
    """FastAPI app에 도메인 예외 handler 등록.

    422 (RequestValidationError)는 FastAPI 기본 형식 그대로 유지.
    """

    @app.exception_handler(InferenceException)
    async def _inference_exception_handler(_request, exc: InferenceException):
        return JSONResponse(
            status_code=500,
            content=exc.error.model_dump(mode="json"),
        )
