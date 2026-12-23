"""An error that already carries its sentence for the owner, in both languages."""


class SaidError(Exception):
    def __init__(self, vi, en, code="", status=400):
        super().__init__(en)
        self.vi, self.en, self.code, self.status = vi, en, code, status

    def say(self, pick):
        return pick(self.vi, self.en)
