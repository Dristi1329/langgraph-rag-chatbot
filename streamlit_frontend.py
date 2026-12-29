import streamlit as st
from langgraph_backend import chatbot
from langchain_core.messages import HumanMessage

CONFIG={'configurable':{'thread_id':'thread-1'}}

#st.session_state->dict->it will not delete previous history
if 'message_history' not in st.session_state:
     st.session_state['message_history']=[]


#loading the conversation history
for message in  st.session_state['message_history']:
     with st.chat_message(message['role']):
          st.text(message['content'])

user_input=st.chat_input('Type here')  #it will show type here input where user can type 


if user_input:

    st.session_state['message_history'].append({'role':'user','content':user_input}) #first add message to message history

    with st.chat_message('user'):
        st.text(user_input)


    response=chatbot.invoke({'message':[HumanMessage(content=user_input)]},config=CONFIG)
    ai_message = response['message'][-1].text

    #first add message to message history
    st.session_state['message_history'].append({'role':'assistant','content':ai_message})     #first add message to message history

    with st.chat_message('assistant'):
            st.text(ai_message)