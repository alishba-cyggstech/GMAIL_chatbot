# gmail_streamlit_bot.py

import streamlit as st

# ⬇️ Import your backend functions
# If your file is named `email_bot.py`, change this import accordingly
from email_bot import invocation, reset_cache

st.set_page_config(
    page_title="Monitoring Report Chatbot",
    page_icon="📧",
    layout="centered",
)

st.title("📧 Monitoring Report Chatbot")
st.caption("Ask questions about your daily monitoring email reports.")


# ---------- SESSION STATE SETUP ----------
if "history" not in st.session_state:
    # Same structure your backend expects: list of {"role": ..., "content": ...}
    st.session_state.history = []


# ---------- SIDEBAR CONTROLS ----------
with st.sidebar:
    st.header("Controls")
    if st.button("🆕 New chat"):
        # Clear both Streamlit history and backend cache
        reset_cache()
        st.session_state.history = []
        st.rerun()

    st.markdown("Use this bot to query your monitoring emails like:")
    st.markdown("- `Show me yesterday's report`  \n- `Which units are in red today?`")


# ---------- RENDER CHAT HISTORY ----------
for msg in st.session_state.history:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])


# ---------- USER INPUT ----------
prompt = st.chat_input("Ask about monitoring reports...")

if prompt:
    # 1) Show user message
    st.session_state.history.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # 2) Get bot response (streaming-style)
    with st.chat_message("assistant"):
        placeholder = st.empty()
        full_response = ""

        try:
            # `invocation` is a generator yielding chunks: {"content": "...", "type": "text"}
            for chunk in invocation(prompt, st.session_state.history):
                content = chunk.get("content", "")
                if not content:
                    continue
                full_response += content
                # Update the assistant message as chunks arrive
                placeholder.markdown(full_response)
        except Exception as e:
            full_response = f"❌ Error: {e}"
            placeholder.markdown(full_response)

    # 3) Save assistant message to history
    st.session_state.history.append({"role": "assistant", "content": full_response})
