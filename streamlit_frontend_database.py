import streamlit as st
from langgraph_database_backend import chatbot,retrieve_all_threads
from langchain_core.messages import HumanMessage
import uuid #to add thread id (task 1)



#******************************************UTILITY FUNCTION***********************************************************************
#(task 1)
def generate_thread_id():
    thread_id=uuid.uuid4()
    return thread_id

#(task 2)
def reset_chat():
    thread_id=generate_thread_id()
    st.session_state['thread_id']=thread_id
    add_thread(st.session_state['thread_id']) #(task 3)
    st.session_state['message_history']=[]

#(task 3)
def add_thread(thread_id):
    if thread_id not in st.session_state['chat_threads']:
        st.session_state['chat_threads'].append(thread_id)

#(task 4)
def load_conversation(thread_id):
    state = chatbot.get_state(config={'configurable': {'thread_id': thread_id}})
    # Check if messages key exists in state values, return empty list if not
    return state.values.get('messages', [])

# to extract only text(this is by myself)from chatgpt
def extract_text(content):
    if isinstance(content, str):
        return content

    if isinstance(content, list):
        return ''.join(
            block['text']
            for block in content
            if isinstance(block, dict) and block.get('type') == 'text'
        )

    return str(content)




#*******************************************SESSION SETUP**************************************************************************
if 'message_history' not in st.session_state:
     st.session_state['message_history']=[]

#(task 1)
if 'thread_id' not in st.session_state:
    st.session_state['thread_id']=generate_thread_id()

#(task 3)
if 'chat_threads' not in st.session_state:
    st.session_state['chat_threads']=retrieve_all_threads()

add_thread(st.session_state['thread_id'])


#********************************************SIDEBAR UI***************************************************************************
st.sidebar.title('Langgraph Chatbot') #(task 1)

if st.sidebar.button('New Chat'): #(task 1)
    reset_chat() #(task 2)

st.sidebar.header('My Coversation') #(task 1)

for thread_id in st.session_state['chat_threads'][::-1]: #(task 3)

    if st.sidebar.button(str(thread_id)): #(task 1+3)
        st.session_state['thread_id']=thread_id
        messages=load_conversation(thread_id) #(task 4)

        #(task 4)
        temp_messages=[]

        for msg in messages:
            if isinstance(msg,HumanMessage):
                role='user'
            else:
                role='assistant'
            # temp_messages.append({'role':role,'content':msg.content})
            temp_messages.append({'role':role,'content':extract_text(msg.content)})

        st.session_state['message_history']=temp_messages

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

    #CONFIG={'configurable':{'thread_id':st.session_state['thread_id']}} #(task 2)

    CONFIG = {
        "configurable": {"thread_id": st.session_state["thread_id"]},
        "metadata": {
            "thread_id": st.session_state["thread_id"]
        },
        "run_name": "chat_turn",
    }

 
    with st.chat_message('assistant'):

        ai_message = st.write_stream(
            block['text']
            for message_chunk, metadata in chatbot.stream(
                {'messages': [HumanMessage(content=user_input)]},
                config=CONFIG,
                stream_mode='messages'
            )
            for block in message_chunk.content
            if isinstance(block, dict) and block.get('type') == 'text'
        )
    st.session_state['message_history'].append({'role':'assistant','content':ai_message})     
