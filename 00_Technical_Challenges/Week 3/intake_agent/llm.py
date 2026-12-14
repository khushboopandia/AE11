from langchain_openai import ChatOpenAI

CHAT_MODEL = "gpt-5.4-mini"


def get_llm() -> ChatOpenAI:
    """The chat model the nodes use. Kept in its own file so nodes can import it without circular imports."""
    return ChatOpenAI(model=CHAT_MODEL)
