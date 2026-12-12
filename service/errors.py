class Problem(Exception):
    def __init__(self, code: str = "not_found", status: int = 404) -> None:
        self.code = code
        self.status = status
        super().__init__(code)
