import streamlit as st

from backend import constantes as assistant
from frontend import session
from frontend.components import elements as el

G, c = session.G(), session.compte()
el.titre("Assistant médical", "bulle")
el.note(assistant.AVERTISSEMENT)
hist = st.session_state.setdefault("chat", [])
question = None
cols = st.columns(len(assistant.SUGGESTIONS))
for col, s in zip(cols, assistant.SUGGESTIONS):
    if col.button(s, key="sugg_" + s, width="stretch"):
        question = s
for role, texte in hist:
    with st.chat_message(role):
        st.markdown(texte)
question = st.chat_input("Posez votre question") or question
if question:
    ok, rep = session.appeler(G.repondre_assistant, c, question)
    if ok:
        hist += [("user", question), ("assistant", rep)]
        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant"):
            st.markdown(rep)
