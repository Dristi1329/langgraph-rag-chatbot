import streamlit as st
from langgraph_backend import chatbot
from langchain_core.messages import HumanMessage

CONFIG={'configurable':{'thread_id':'thread-1'}}

#*******************************************SESSION SETUP**************************************************************************
if 'message_history' not in st.session_state:
     st.session_state['message_history']=[]

#********************************************MAIN UI************************************************************************************
#loading the conversation history
for message in  st.session_state['message_history']:
     with st.chat_message(message['role']):
          st.text(message['content'])

user_input=st.chat_input('Type here')  #it will show type here input where user can type 


if user_input:

    st.session_state['message_history'].append({'role':'user','content':user_input}) #first add message to message history

    with st.chat_message('user'):
        st.text(user_input)



    #first add message to message history
    #code to add streaming
 
    with st.chat_message('assistant'):

        ai_message = st.write_stream(
            block['text']
            for message_chunk, metadata in chatbot.stream(
                {'message': [HumanMessage(content=user_input)]},
                config=CONFIG,
                stream_mode='messages'
            )
            for block in message_chunk.content
            if isinstance(block, dict) and block.get('type') == 'text'
        )
    st.session_state['message_history'].append({'role':'assistant','content':ai_message})     
