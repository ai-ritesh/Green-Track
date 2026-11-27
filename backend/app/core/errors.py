from fastapi import HTTPException


class ApiError(HTTPException):
    def __init__(self, status: int, code: str, message: str, **fields):
        super().__init__(status, {"code": code, "message": message, **fields})
