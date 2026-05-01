"""
Wikipedia RAG Chat Assistant — Streamlit App
==============================================
A ChatGPT-style interface for asking questions about famous people and places.
All processing happens locally using Ollama + ChromaDB.

Run with:
    streamlit run app.py
"""

import time
import streamlit as st
from generate import generate_answer
from embed_store import get_chroma_collection

# ── Page configuration ─────────────────────────────────────────────────────────

st.set_page_config(
    page_title="WikiRAG",
    page_icon="🌐",
    layout="centered",
    menu_items={
        "Get help": None,
        "Report a Bug": None,
        "About": None,
    },
)

# ── Custom CSS for a polished look ─────────────────────────────────────────────

st.markdown("""
<style>
    /* Global font */
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');
    html, body, [class*="css"] {
        font-family: 'Inter', sans-serif;
    }

    /* Title styling */
    .main-title {
        text-align: center;
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        font-size: 2.5rem;
        font-weight: 700;
        margin-bottom: 0;
        padding-bottom: 0;
    }
    .sub-title {
        text-align: center;
        color: #888;
        font-size: 1rem;
        margin-top: 0;
        padding-top: 0;
        margin-bottom: 1.5rem;
    }

    /* Sidebar styling */
    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #1a1a2e 0%, #16213e 100%);
    }
    [data-testid="stSidebar"] * {
        color: #e0e0e0 !important;
    }
    [data-testid="stSidebar"] button p,
    [data-testid="stSidebar"] button span,
    [data-testid="stSidebar"] button {
        color: #1a1a2e !important;
    }

    /* Source expander */
    .source-chip {
        display: inline-block;
        background: linear-gradient(135deg, #667eea22, #764ba222);
        border: 1px solid #667eea44;
        border-radius: 12px;
        padding: 2px 10px;
        margin: 2px 4px;
        font-size: 0.8rem;
        color: #667eea;
    }

    /* Metrics */
    .metric-card {
        background: linear-gradient(135deg, #667eea11, #764ba211);
        border: 1px solid #667eea22;
        border-radius: 12px;
        padding: 12px 16px;
        margin: 4px 0;
        text-align: center;
    }
    .metric-value {
        font-size: 1.4rem;
        font-weight: 700;
        color: #667eea;
    }
    .metric-label {
        font-size: 0.75rem;
        color: #999;
        text-transform: uppercase;
        letter-spacing: 0.05em;
    }

    /* Chat input */
    .stChatInput > div {
        border-radius: 16px !important;
    }

    /* Hide Streamlit footer and toolbar (Deploy button) */
    footer {visibility: hidden;}
    .stAppToolbar {display: none !important;}
    header[data-testid="stHeader"] {display: none !important;}
</style>
""", unsafe_allow_html=True)


# ── Session state initialization ───────────────────────────────────────────────

if "messages" not in st.session_state:
    st.session_state.messages = []
if "show_sources" not in st.session_state:
    st.session_state.show_sources = True


# ── Sidebar ────────────────────────────────────────────────────────────────────

with st.sidebar:
    st.markdown("## 🌐 WikiRAG")
    st.markdown("---")

    # DB stats
    try:
        col = get_chroma_collection()
        chunk_count = col.count()
    except Exception:
        chunk_count = 0

    st.markdown(f"""
    <div class="metric-card">
        <div class="metric-value">{chunk_count}</div>
        <div class="metric-label">Indexed Chunks</div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("")
    st.session_state.show_sources = st.toggle("Show Sources", value=st.session_state.show_sources)

    st.markdown("---")

    if st.button("🗑️  Clear Chat", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

    st.markdown("---")
    st.markdown("##### Try asking:")
    example_queries = [
        "Who was Albert Einstein?",
        "Where is the Eiffel Tower?",
        "Compare Messi and Ronaldo",
        "What is Machu Picchu?",
        "Which place is in Turkey?",
    ]
    for eq in example_queries:
        if st.button(eq, key=f"ex_{eq}", use_container_width=True):
            st.session_state.pending_query = eq
            st.rerun()

    st.markdown("---")
    st.markdown(
        "<div style='text-align:center; font-size:0.7rem; color:#666;'>"
        "Powered by Ollama · ChromaDB · Streamlit<br>"
        "All data processed locally 🔒"
        "</div>",
        unsafe_allow_html=True,
    )


# ── Main chat area ────────────────────────────────────────────────────────────

st.markdown('<p class="main-title">🌐 WikiRAG Assistant</p>', unsafe_allow_html=True)
st.markdown(
    '<p class="sub-title">Ask me about famous people and places. Everything runs locally on your machine</p>',
    unsafe_allow_html=True,
)


def _render_sources(sources, query_type, latency):
    """Render source information under an answer."""
    with st.expander(f"📚 Sources ({len(sources)} chunks · {query_type} query · {latency:.1f}s)"):
        for i, src in enumerate(sources, 1):
            st.markdown(
                f"**[{i}] {src['source']}** "
                f"<span class='source-chip'>{src['type']}</span> "
                f"(distance: {src['distance']:.4f})",
                unsafe_allow_html=True,
            )
            st.markdown(f"> {src['text'][:300]}{'…' if len(src['text']) > 300 else ''}")
            if i < len(sources):
                st.markdown("---")


# Display chat history
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        # Show sources if they exist and toggle is on
        if msg["role"] == "assistant" and st.session_state.show_sources:
            sources = msg.get("sources", [])
            query_type = msg.get("query_type", "")
            latency = msg.get("latency", 0)
            if sources:
                _render_sources(sources, query_type, latency)


# ── Handle user input ─────────────────────────────────────────────────────────

# Check for pending query from sidebar example buttons
pending = st.session_state.pop("pending_query", None)
user_input = st.chat_input("Ask about a famous person or place …")
query = pending or user_input

if query:
    # Display user message
    st.session_state.messages.append({"role": "user", "content": query})
    with st.chat_message("user"):
        st.markdown(query)

    # Generate response
    with st.chat_message("assistant"):
        start_time = time.time()

        # Build chat history for context (exclude system metadata)
        chat_history = [
            {"role": m["role"], "content": m["content"]}
            for m in st.session_state.messages[:-1]  # exclude current query
        ]

        try:
            stream, chunks, query_type = generate_answer(
                query, chat_history=chat_history
            )

            # Stream the response
            answer = st.write_stream(stream)

            elapsed = time.time() - start_time

            # Show sources
            if st.session_state.show_sources and chunks:
                _render_sources(chunks, query_type, elapsed)

            # Save to session state
            st.session_state.messages.append({
                "role": "assistant",
                "content": answer,
                "sources": chunks,
                "query_type": query_type,
                "latency": elapsed,
            })

        except Exception as e:
            error_msg = str(e)
            if "connection" in error_msg.lower() or "refused" in error_msg.lower():
                st.error(
                    "⚠️ Could not connect to Ollama. "
                    "Please make sure Ollama is running (`ollama serve`)."
                )
            else:
                st.error(f"⚠️ An error occurred: {error_msg}")

            st.session_state.messages.append({
                "role": "assistant",
                "content": f"Error: {error_msg}",
            })
