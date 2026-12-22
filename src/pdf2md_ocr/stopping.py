"""Stop a DocTags loop only when a second model can try the page."""

import re

from docling.models.utils.generation_utils import GenerationStopper


class RepeatedTextStopper(GenerationStopper):
    # Require the same nonempty text at the same coordinates 16 times.
    # Real rows can have identical labels in different positions. Never
    # interpret table cells, lists or page furniture as repeated text.
    _text = re.compile(r"<text>(?:<loc_[0-9]{1,4}>){4}([^<>\s][^<>\r\n]{0,79})")

    def should_stop(self, s: str) -> bool:
        if not s.endswith("</text>"):
            return False
        blocks = s.removeprefix("<doctag>").split("</text>")[:-1]
        if len(blocks) < 16 or len({b.strip() for b in blocks[-16:]}) != 1:
            return False
        # Only a page consisting entirely of the same line can be replaced
        # wholesale by the fallback. Leave mixed pages to finish naturally.
        last = self._text.fullmatch(blocks[-1].strip())
        return bool(last) and all(
            (m := self._text.fullmatch(block.strip())) and m[1] == last[1]
            for block in blocks[:-16]
        )
