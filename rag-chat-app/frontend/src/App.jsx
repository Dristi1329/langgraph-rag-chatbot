import { useEffect, useRef, useState } from "react";
import "./App.css";
import ReactMarkdown from "react-markdown";

const API = "http://127.0.0.1:8000";

const SUGGESTED_PROMPTS = [
  "Summarize the uploaded PDF into key bullet points",
  "List the companies and roles mentioned in this resume",
  "Search the web for the latest news on LangGraph",
  "Compare two technical approaches concisely",
];

function App() {
  const [threadId, setThreadId] = useState(null);
  const [threads, setThreads] = useState([]);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [toolStatus, setToolStatus] = useState("");
  const [document, setDocument] = useState(null);
  const [toast, setToast] = useState(null);

  const messagesEndRef = useRef(null);

  function showToast(message, type = "success") {
    setToast({ message, type });
    setTimeout(() => setToast(null), 3500);
  }

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, toolStatus]);

  async function loadThreads() {
    try {
      const response = await fetch(`${API}/api/chats`);
      const data = await response.json();
      const threadIds = data.threads || [];

      const threadsWithTitles = await Promise.all(
        threadIds.map(async (thread) => {
          const id =
            typeof thread === "string"
              ? thread
              : thread.thread_id || thread.id;

          try {
            const res = await fetch(`${API}/api/chats/${id}/messages`);
            const chatData = await res.json();
            const firstUserMessage = chatData.messages?.find(
              (msg) => msg.role === "user"
            );

            let title = firstUserMessage ? firstUserMessage.content : "New chat";
            if (title.length > 32) {
              title = title.substring(0, 32) + "...";
            }

            return { thread_id: id, title };
          } catch {
            return { thread_id: id, title: "New chat" };
          }
        })
      );

      setThreads(threadsWithTitles);
    } catch (error) {
      console.error("Error loading chats:", error);
    }
  }

  async function createChat() {
    try {
      const response = await fetch(`${API}/api/chats`, { method: "POST" });
      const data = await response.json();

      setThreadId(data.thread_id);
      setMessages([]);
      setDocument(null);
      setToolStatus("");

      await loadThreads();
      return data.thread_id;
    } catch (error) {
      console.error("Error creating chat:", error);
      return null;
    }
  }



  async function deleteChat(e, id) {
    e.stopPropagation(); // Prevents loading the chat when clicking delete

    try {
      const response = await fetch(`${API}/api/chats/${id}`, {
        method: "DELETE",
      });

      if (!response.ok) {
        throw new Error("Failed to delete chat");
      }

      setThreads((prev) => prev.filter((t) => t.thread_id !== id));

      // If the deleted chat was currently open, start a fresh one
      if (threadId === id) {
        await createChat();
      }

      showToast("Conversation deleted.");
    } catch (error) {
      console.error("Delete error:", error);
      showToast(error.message, "error");
    }
  }

  async function loadChat(id) {
    try {
      const response = await fetch(`${API}/api/chats/${id}/messages`);
      const data = await response.json();

      setThreadId(id);
      setMessages(data.messages || []);
      setDocument(data.document || null);
      setToolStatus("");
    } catch (error) {
      console.error("Error loading conversation:", error);
    }
  }

  useEffect(() => {
    async function initialize() {
      await loadThreads();
      await createChat();
    }
    initialize();
  }, []);

  async function sendMessage(e, overrideMessage = null) {
    if (e) e.preventDefault();

    const message = (overrideMessage ?? input).trim();
    if (!message || loading) return;

    let activeThread = threadId;
    if (!activeThread) activeThread = await createChat();
    if (!activeThread) return;

    setInput("");
    setLoading(true);
    setToolStatus("");

    setMessages((prev) => [
      ...prev,
      { role: "user", content: message },
      { role: "assistant", content: "" },
    ]);

    try {
      const response = await fetch(`${API}/api/chats/${activeThread}/messages`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message }),
      });

      if (!response.ok) throw new Error("Failed to send message");
      if (!response.body) throw new Error("Streaming response is not supported");

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const events = buffer.split("\n\n");
        buffer = events.pop() || "";

        for (const eventText of events) {
          const dataLine = eventText
            .split("\n")
            .find((line) => line.startsWith("data:"));
          if (!dataLine) continue;

          const event = JSON.parse(dataLine.slice(5).trim());

          if (event.type === "text") {
            setMessages((prev) => {
              const updated = [...prev];
              const lastIndex = updated.length - 1;
              if (lastIndex < 0) return prev;
              updated[lastIndex] = {
                ...updated[lastIndex],
                content: updated[lastIndex].content + event.content,
              };
              return updated;
            });
          }

          if (event.type === "tool") {
            setToolStatus(`Using tool: ${event.name}`);
          }

          if (event.type === "error") {
            throw new Error(event.message);
          }

          if (event.type === "done") {
            setToolStatus("");
          }
        }
      }

      buffer += decoder.decode();
      if (buffer.trim()) {
        const dataLine = buffer
          .split("\n")
          .find((line) => line.startsWith("data:"));
        if (dataLine) {
          const event = JSON.parse(dataLine.slice(5).trim());
          if (event.type === "text") {
            setMessages((prev) => {
              const updated = [...prev];
              const lastIndex = updated.length - 1;
              updated[lastIndex] = {
                ...updated[lastIndex],
                content: updated[lastIndex].content + event.content,
              };
              return updated;
            });
          }
        }
      }

      await loadThreads();
    } catch (error) {
      console.error("Chat error:", error);
      setMessages((prev) => {
        const updated = [...prev];
        const lastIndex = updated.length - 1;
        updated[lastIndex] = {
          ...updated[lastIndex],
          content: "Something went wrong: " + error.message,
        };
        return updated;
      });
    } finally {
      setLoading(false);
      setToolStatus("");
    }
  }

  async function uploadPDF(e) {
    const file = e.target.files[0];
    if (!file || !threadId) return;

    if (!file.name.toLowerCase().endsWith(".pdf")) {
      showToast("Please upload a valid PDF file.", "error");
      return;
    }

    const formData = new FormData();
    formData.append("file", file);
    setUploading(true);

    try {
      const response = await fetch(`${API}/api/chats/${threadId}/upload`, {
        method: "POST",
        body: formData,
      });

      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "PDF upload failed");

      setDocument(data.document);
      showToast(`Indexed "${data.document?.filename || file.name}" successfully.`);
    } catch (error) {
      console.error("Upload error:", error);
      showToast(error.message, "error");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  }

  return (
    <div className="app">
      {toast && (
        <div className={`toast toast-${toast.type}`}>
          <span>{toast.message}</span>
        </div>
      )}

      {/* Sidebar */}
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M12 2L2 7l10 5 10-5-10-5z" />
              <path d="M2 17l10 5 10-5" />
              <path d="M2 12l10 5 10-5" />
            </svg>
          </div>
          <div>
            <h2 className="logo">DocuMind AI</h2>
            <span className="logo-sub">RAG Assistant</span>
          </div>
        </div>

        <div className="sidebar-actions">
          <button className="new-chat-btn" onClick={createChat}>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <line x1="12" y1="5" x2="12" y2="19" />
              <line x1="5" y1="12" x2="19" y2="12" />
            </svg>
            New Chat
          </button>

          <label className={`upload-btn ${uploading ? "disabled" : ""}`}>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
              <polyline points="17 8 12 3 7 8" />
              <line x1="12" y1="3" x2="12" y2="15" />
            </svg>
            {uploading ? "Indexing PDF..." : "Upload PDF"}
            <input
              type="file"
              accept=".pdf"
              onChange={uploadPDF}
              disabled={uploading}
              hidden
            />
          </label>
        </div>

        <div className="history">
          <h3>Recent Conversations</h3>
          {threads.length === 0 ? (
            <p className="empty-history">No conversations yet</p>
          ) : (
            // threads.map((thread) => (
            //   <button
            //     key={thread.thread_id}
            //     className={`history-item ${
            //       threadId === thread.thread_id ? "active" : ""
            //     }`}
            //     onClick={() => loadChat(thread.thread_id)}
            //     title={thread.title}
            //   >
            //     <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            //       <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
            //     </svg>
            //     <span>{thread.title}</span>
            //   </button>
            // ))
            threads.map((thread) => (
              <div
                key={thread.thread_id}
                className={`history-item ${
                  threadId === thread.thread_id ? "active" : ""
                }`}
                onClick={() => loadChat(thread.thread_id)}
                title={thread.title}
              >
                <div className="history-item-content">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
                  </svg>
                  <span>{thread.title}</span>
                </div>

                <button
                  type="button"
                  className="delete-chat-btn"
                  onClick={(e) => deleteChat(e, thread.thread_id)}
                  aria-label="Delete conversation"
                  title="Delete chat"
                >
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                    <line x1="18" y1="6" x2="6" y2="18" />
                    <line x1="6" y1="6" x2="18" y2="18" />
                  </svg>
                </button>
              </div>
            ))
          )}
        </div>

        {/* <div className="sidebar-footer">
          <div className="status-dot" />
          <span>Backend Connected</span>
        </div> */}
      </aside>

      {/* Main Chat Area */}
      <main className="chat-area">
        <header className="chat-header">
          <div className="header-left">
            <h2>AI Assistant</h2>
            <span className="model-badge">RAG + Web Search</span>
          </div>

          {document && (
            <div className="document-badge">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                <polyline points="14 2 14 8 20 8" />
              </svg>
              <span>{document.filename || "Uploaded PDF"}</span>
            </div>
          )}
        </header>

        <div className="messages">
          <div className="messages-inner">
            {messages.length === 0 && (
              <div className="welcome">
                {/* <div className="welcome-badge">LangGraph Powered</div> */}
                <h1>How can I help you today?</h1>
                <p>
                  Ask questions, search the web in real time, or upload a PDF
                  from the sidebar to chat directly with your documents.
                </p>

                <div className="prompt-grid">
                  {SUGGESTED_PROMPTS.map((prompt, idx) => (
                    <button
                      key={idx}
                      className="prompt-card"
                      onClick={() => sendMessage(null, prompt)}
                    >
                      <span>{prompt}</span>
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((msg, index) => {
              const isStreaming =
                loading && index === messages.length - 1 && msg.role === "assistant";

              return (
                <div key={index} className={`message ${msg.role}`}>
                  <div className="avatar">
                    {msg.role === "user" ? "U" : "AI"}
                  </div>
                  <div className="message-content">
                    <span className="role-label">
                      {msg.role === "user" ? "You" : "Assistant"}
                    </span>
                    {/* <div className="message-text">
                      {msg.content || (isStreaming ? "" : "...")}
                      {isStreaming && <span className="cursor-blink" />}
                    </div> */}
                    <div className="message-text">
                      {msg.role === "assistant" ? (
                        <ReactMarkdown>{msg.content || (isStreaming ? "" : "...")}</ReactMarkdown>
                      ) : (
                        msg.content
                      )}
                      {isStreaming && <span className="cursor-blink" />}
                    </div>
                  </div>
                </div>
              );
            })}

            {toolStatus && (
              <div className="tool-status">
                <span className="spinner" />
                <span>{toolStatus}</span>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>
        </div>

        {/* Input Area */}
        <div className="input-wrapper">
          <form className="input-area" onSubmit={sendMessage}>
            <input
              type="text"
              placeholder="Ask anything or query your uploaded PDF..."
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={loading}
            />
            <button
              type="submit"
              disabled={loading || !input.trim()}
              aria-label="Send message"
            >
              {loading ? (
                <span className="spinner light" />
              ) : (
                <>
                  <span>Send</span>
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                    <line x1="22" y1="2" x2="11" y2="13" />
                    <polygon points="22 2 15 22 11 13 2 9 22 2" />
                  </svg>
                </>
              )}
            </button>
          </form>
          <p className="disclaimer">
            AI responses can be inaccurate. Verify critical details against your source document.
          </p>
        </div>
      </main>
    </div>
  );
}

export default App;








// import { useEffect, useState } from "react";
// import "./App.css";

// const API = "http://127.0.0.1:8000";

// function App() {
//   const [threadId, setThreadId] = useState(null);
//   const [threads, setThreads] = useState([]);
//   const [messages, setMessages] = useState([]);
//   const [input, setInput] = useState("");
//   const [loading, setLoading] = useState(false);
//   const [toolStatus, setToolStatus] = useState("");
//   const [document, setDocument] = useState(null);

//   // Fetch all conversations

//   async function loadThreads() {
//     try {
//       const response = await fetch(`${API}/api/chats`);
//       const data = await response.json();

//       const threadIds = data.threads || [];

//       // Fetch messages for each conversation to generate its title
//       const threadsWithTitles = await Promise.all(
//         threadIds.map(async (thread) => {
//           const id =
//             typeof thread === "string"
//               ? thread
//               : thread.thread_id || thread.id;

//           try {
//             const res = await fetch(
//               `${API}/api/chats/${id}/messages`
//             );

//             const chatData = await res.json();

//             const firstUserMessage = chatData.messages.find(
//               (msg) => msg.role === "user"
//             );

//             let title = firstUserMessage
//               ? firstUserMessage.content
//               : "New chat";

//             // Limit title length
//             if (title.length > 30) {
//               title = title.substring(0, 30) + "...";
//             }

//             return {
//               thread_id: id,
//               title: title,
//             };
//           } catch (error) {
//             return {
//               thread_id: id,
//               title: "New chat",
//             };
//           }
//         })
//       );

//       setThreads(threadsWithTitles);

//     } catch (error) {
//       console.error("Error loading chats:", error);
//     }
//   }


//   // Create a new conversation
//   async function createChat() {
//     try {
//       const response = await fetch(`${API}/api/chats`, {
//         method: "POST",
//       });

//       const data = await response.json();

//       setThreadId(data.thread_id);
//       setMessages([]);
//       setDocument(null);

//       await loadThreads();

//       return data.thread_id;
//     } catch (error) {
//       console.error("Error creating chat:", error);
//       return null;
//     }
//   }

//   // Load an existing conversation
//   async function loadChat(id) {
//     try {
//       const response = await fetch(
//         `${API}/api/chats/${id}/messages`
//       );

//       const data = await response.json();

//       setThreadId(id);
//       setMessages(data.messages || []);
//       setDocument(data.document || null);
//       setToolStatus("");
//     } catch (error) {
//       console.error("Error loading conversation:", error);
//     }
//   }

//   // Initialize application
//   useEffect(() => {
//     async function initialize() {
//       await loadThreads();
//       await createChat();
//     }

//     initialize();
//   }, []);

//   // Send message and receive streamed response
 
// async function sendMessage(e) {
//   e.preventDefault();

//   const message = input.trim();

//   if (!message || loading) return;

//   let activeThread = threadId;

//   if (!activeThread) {
//     activeThread = await createChat();
//   }

//   if (!activeThread) return;

//   setInput("");
//   setLoading(true);
//   setToolStatus("");

//   setMessages((prev) => [
//     ...prev,
//     { role: "user", content: message },
//     { role: "assistant", content: "" },
//   ]);

//   try {
//     const response = await fetch(
//       `${API}/api/chats/${activeThread}/messages`,
//       {
//         method: "POST",
//         headers: {
//           "Content-Type": "application/json",
//         },
//         body: JSON.stringify({ message }),
//       }
//     );

//     if (!response.ok) {
//       throw new Error("Failed to send message");
//     }

//     if (!response.body) {
//       throw new Error("Streaming response is not supported");
//     }

//     const reader = response.body.getReader();
//     const decoder = new TextDecoder();

//     let buffer = "";

//     while (true) {
//       const { value, done } = await reader.read();

//       if (done) break;

//       buffer += decoder.decode(value, { stream: true });

//       const events = buffer.split("\n\n");
//       buffer = events.pop() || "";

//       for (const eventText of events) {
//         const dataLine = eventText
//           .split("\n")
//           .find((line) => line.startsWith("data:"));

//         if (!dataLine) continue;

//         const event = JSON.parse(dataLine.slice(5).trim());

//         if (event.type === "text") {
//           console.log("Received text chunk:", event.content);

//           setMessages((prev) => {
//             const updated = [...prev];
//             const lastIndex = updated.length - 1;

//             if (lastIndex < 0) return prev;

//             updated[lastIndex] = {
//               ...updated[lastIndex],
//               content: updated[lastIndex].content + event.content,
//             };

//             return updated;
//           });
//         }

//         if (event.type === "tool") {
//           setToolStatus(`Using tool: ${event.name}`);
//         }

//         if (event.type === "error") {
//           throw new Error(event.message);
//         }

//         if (event.type === "done") {
//           setToolStatus("");
//         }
//       }
//     }

//     // Process any remaining buffered event
//     buffer += decoder.decode();

//     if (buffer.trim()) {
//       const dataLine = buffer
//         .split("\n")
//         .find((line) => line.startsWith("data:"));

//       if (dataLine) {
//         const event = JSON.parse(dataLine.slice(5).trim());

//         if (event.type === "text") {
//           setMessages((prev) => {
//             const updated = [...prev];
//             const lastIndex = updated.length - 1;

//             updated[lastIndex] = {
//               ...updated[lastIndex],
//               content: updated[lastIndex].content + event.content,
//             };

//             return updated;
//           });
//         }
//       }
//     }

//     await loadThreads();

//   } catch (error) {
//     console.error("Chat error:", error);

//     setMessages((prev) => {
//       const updated = [...prev];
//       const lastIndex = updated.length - 1;

//       updated[lastIndex] = {
//         ...updated[lastIndex],
//         content: "Something went wrong: " + error.message,
//       };

//       return updated;
//     });

//   } finally {
//     setLoading(false);
//     setToolStatus("");
//   }
// }


//   // Upload PDF
//   async function uploadPDF(e) {
//     const file = e.target.files[0];

//     if (!file || !threadId) return;

//     if (!file.name.toLowerCase().endsWith(".pdf")) {
//       alert("Please upload a PDF file.");
//       return;
//     }

//     const formData = new FormData();
//     formData.append("file", file);

//     try {
//       const response = await fetch(
//         `${API}/api/chats/${threadId}/upload`,
//         {
//           method: "POST",
//           body: formData,
//         }
//       );

//       const data = await response.json();

//       if (!response.ok) {
//         throw new Error(data.detail || "PDF upload failed");
//       }

//       setDocument(data.document);
//       alert("PDF uploaded and indexed successfully!");
//     } catch (error) {
//       console.error("Upload error:", error);
//       alert(error.message);
//     }

//     e.target.value = "";
//   }

//   return (
//     <div className="app">

//       {/* Sidebar */}
//       <aside className="sidebar">

//         <h2 className="logo">RAG Chatbot</h2>

//         <button
//           className="new-chat-btn"
//           onClick={createChat}
//         >
//           + New Chat
//         </button>

//         <label className="upload-btn">
//           Upload PDF
//           <input
//             type="file"
//             accept=".pdf"
//             onChange={uploadPDF}
//             hidden
//           />
//         </label>


//         <div className="history">
//           <h3>Recent Conversations</h3>

//           {threads.map((thread) => (
//             <button
//               key={thread.thread_id}
//               className={`history-item ${threadId === thread.thread_id ? "active" : ""
//                 }`}
//               onClick={() => loadChat(thread.thread_id)}
//               title={thread.title}
//             >
//               {thread.title}
//             </button>
//           ))}
//         </div>


//       </aside>

//       {/* Main Chat Area */}
//       <main className="chat-area">

//         <header className="chat-header">
//           <h2>AI Assistant</h2>

//           {document && (
//             <span className="document-name">
//               PDF: {document.filename || "Uploaded"}
//             </span>
//           )}
//         </header>

//         <div className="messages">

//           {messages.length === 0 && (
//             <div className="welcome">
//               <h1>How can I help you today?</h1>
//               <p>
//                 Ask questions, search the web, or upload a PDF
//                 to chat with your documents.
//               </p>
//             </div>
//           )}

//           {messages.map((msg, index) => (
//             <div
//               key={index}
//               className={`message ${msg.role}`}
//             >
//               <div className="message-content">
//                 <strong>
//                   {msg.role === "user" ? "You" : "Assistant"}
//                 </strong>

//                 <p>{msg.content}</p>
//               </div>
//             </div>
//           ))}

//           {toolStatus && (
//             <div className="tool-status">
//               {toolStatus}
//             </div>
//           )}

//         </div>

//         {/* Input Area */}
//         <form className="input-area" onSubmit={sendMessage}>

//           <input
//             type="text"
//             placeholder="Message AI Assistant..."
//             value={input}
//             onChange={(e) => setInput(e.target.value)}
//             disabled={loading}
//           />

//           <button
//             type="submit"
//             disabled={loading || !input.trim()}
//           >
//             {loading ? "Thinking..." : "Send"}
//           </button>

//         </form>

//       </main>
//     </div>
//   );
// }

// export default App;
