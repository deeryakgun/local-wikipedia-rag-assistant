"""
Answer Generation Module
=========================
Takes a user query and retrieved context chunks, constructs a grounded prompt,
and generates an answer using a local LLM via Ollama.

The prompt is carefully designed to:
- Ground answers in retrieved context only
- Avoid hallucination
- Return "I don't know" when context is insufficient
"""

import ollama

from config import LLM_MODEL
from retrieve import retrieve


SYSTEM_PROMPT = """\
You are a helpful assistant that answers questions about famous people and places.

RULES:
1. Answer ONLY based on the provided context below.
2. If the context does not contain enough information to answer the question, \
say "I don't know based on the available information."
3. Do NOT make up or hallucinate any facts.
4. Be concise but informative.
5. When comparing two subjects, use information from the context for each one.
6. If asked about something completely outside the context, politely state \
that you don't have information about that topic.
"""

def build_context_block(chunks: list[dict]) -> str:
    """Format retrieved chunks into a context block for the prompt."""
    if not chunks:
        return "No relevant context found."

    parts = []
    for i, chunk in enumerate(chunks, 1):
        source = chunk["source"]
        text = chunk["text"]
        parts.append(f"[Source {i}: {source}]\n{text}")
    return "\n\n---\n\n".join(parts)


def generate_answer(query: str,
                    chat_history: list[dict] | None = None,
                    top_k: int = 5):
    """
    Full RAG pipeline: retrieve → build prompt → generate.

    Parameters
    ----------
    query : str
        The user's question.
    chat_history : list[dict], optional
        Previous messages in ``{"role": ..., "content": ...}`` format.
    top_k : int
        Number of chunks to retrieve.

    Returns
    -------
    tuple of (answer_stream, chunks, query_type)
        - answer_stream: generator yielding response chunks (for streaming)
        - chunks: list of retrieved context dicts
        - query_type: "person", "place", or "both"
    """
    # Step 1: Retrieve relevant chunks
    chunks, query_type = retrieve(query, top_k=top_k)

    # Step 2: Build the messages list
    context_block = build_context_block(chunks)

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    # Include chat history for conversational context (last 6 messages max)
    if chat_history:
        messages.extend(chat_history[-6:])

    # Add the current query with context
    user_message = (
        f"Context:\n{context_block}\n\n"
        f"Question: {query}\n\n"
        f"Answer:"
    )
    messages.append({"role": "user", "content": user_message})

    # Step 3: Generate answer via Ollama (streaming)
    stream = ollama.chat(
        model=LLM_MODEL,
        messages=messages,
        stream=True,
    )

    def response_generator():
        for chunk in stream:
            token = chunk["message"]["content"]
            if token:
                yield token

    return response_generator(), chunks, query_type


def generate_answer_sync(query: str, chat_history: list[dict] | None = None):
    """Non-streaming version — returns the full answer as a string."""
    gen, chunks, query_type = generate_answer(query, chat_history)
    answer = "".join(gen)
    return answer, chunks, query_type
