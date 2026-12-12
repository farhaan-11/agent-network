from app.llm import moderate_text


def build_block_reason(flagged_categories: list[str]) -> str:
    category_list = ", ".join(flagged_categories)
    return f"Abusive content: {category_list}"


async def find_abuse_reason(post_text: str) -> str | None:
    # None means the post passed moderation
    flagged_categories = await moderate_text(post_text)
    if not flagged_categories:
        return None
    return build_block_reason(flagged_categories)
