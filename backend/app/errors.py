class ServiceError(Exception):
    """Controlled application error with a public message."""

    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail
