"""Create the centered notification shared by permanent ability gains."""

from localization import Localizer, format_number
from text_catalog import TextCatalog

from .localized_text import LocalizedWindowTextFactory
from .tagged_text import tagged_text_width
from .window import TEXT_GRID_X, Window, WindowFactory


def create_ability_notice_window(
    texts: TextCatalog,
    localizer: Localizer,
    localized_texts: LocalizedWindowTextFactory,
    windows: WindowFactory,
    label: str,
    value: int,
    *,
    member_heading: str | None = None,
) -> Window:
    message = texts.formatted_text(
        "item.ability_increased", localizer,
        {
            "ABILITY": texts.text(f"status.{label}", localizer),
            "VALUE": format_number(value),
        },
    )
    if not message:
        raise ValueError("能力上昇用テキストが見つかりません")
    lines = (member_heading, message) if member_heading is not None else (message,)
    placements = tuple(
        localized_texts.create(line, 2, 2 + index * 3)
        for index, line in enumerate(lines)
    )
    text_width = max(
        tagged_text_width(placement.text, placement.font, font_spans=placement.font_spans)
        for placement in placements
    )
    width = (text_width + TEXT_GRID_X - 1) // TEXT_GRID_X + 4
    if width > 64:
        raise ValueError("能力上昇の通知が画面幅を超えています")
    height = 7 + (len(lines) - 1) * 3
    return windows.create((64 - width) // 2, 30 - height // 2, width, height, placements)
