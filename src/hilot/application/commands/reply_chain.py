from collections.abc import Callable

from hilot.domain.interfaces.adapters.messenger import MessageContentReader
from hilot.domain.value_objects.message import MessageContent


# a command on a message without what it takes goes on to the message that one replies to, and so on
class ReplyChain:
    def __init__(self, content_reader: MessageContentReader) -> None:
        self._content_reader: MessageContentReader = content_reader

    # the first message with what the command takes, or else the last one, which the command answers about as it is
    async def find(
        self, *, content: MessageContent, takes: Callable[[MessageContent], bool]
    ) -> MessageContent:
        while not takes(content) and content.reply is not None:
            content = await self._content_reader.read_content(content.reply)

        return content
