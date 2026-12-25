class ModelUnavailable(RuntimeError):
    def __init__(self, message, rejected=False):
        super().__init__(message)
        self.rejected = rejected  # the same request would be refused again
