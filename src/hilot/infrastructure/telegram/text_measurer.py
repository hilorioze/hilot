from typing import override

from hilot.domain.interfaces.adapters.text_measurer import TextMeasurer

from .parsing import count_utf16


class TelegramTextMeasurer(TextMeasurer):
    # telegram counts the limits in utf-16 code units
    @override
    def measure(self, text: str) -> int:
        return count_utf16(text)
