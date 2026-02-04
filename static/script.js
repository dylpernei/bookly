let customTotalTokens = 0;
let mcpTotalTokens = 0;
let messageCount = 0;

async function sendMessage() {
  const input = document.getElementById("userInput");
  const message = input.value.trim();

  if (!message) return;

  // Disable input
  input.disabled = true;
  document.getElementById("sendBtn").disabled = true;
  input.value = "";

  // Add user message to both chats
  addMessage("custom", message, "user");
  addMessage("mcp", message, "user");

  // Show typing indicators
  const customTyping = addMessage("custom", "Typing...", "bot", true);
  const mcpTyping = addMessage("mcp", "Typing...", "bot", true);

  try {
    // Send to both agents simultaneously
    const [customResponse, mcpResponse] = await Promise.all([
      fetch("/chat/custom", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: message }),
      }).then((r) => r.json()),
      fetch("/chat/mcp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: message }),
      }).then((r) => r.json()),
    ]);

    // Remove typing indicators
    customTyping.remove();
    mcpTyping.remove();

    // Add responses
    addMessage("custom", customResponse.response, "bot");
    addMessage("mcp", mcpResponse.response, "bot");

    // Update stats
    customTotalTokens += customResponse.tokens;
    mcpTotalTokens += mcpResponse.tokens;
    messageCount++;

    updateStats("custom", customResponse);
    updateStats("mcp", mcpResponse);
    updateComparison();
  } catch (error) {
    customTyping.remove();
    mcpTyping.remove();
    addMessage("custom", "Error: Could not get response", "bot");
    addMessage("mcp", "Error: Could not get response", "bot");
  }

  // Re-enable input
  input.disabled = false;
  document.getElementById("sendBtn").disabled = false;
  input.focus();
}

function addMessage(agentType, text, sender, isTyping = false) {
  const messagesDiv = document.getElementById(`${agentType}Messages`);
  const messageDiv = document.createElement("div");
  messageDiv.className = `message ${sender}-message`;
  if (isTyping) messageDiv.classList.add("typing");

  const agentName = agentType === "custom" ? "Custom Agent" : "MCP Agent";
  const displayText =
    sender === "bot" ? `<strong>${agentName}:</strong> ${text}` : text;

  messageDiv.innerHTML = `<div class="message-content">${displayText}</div>`;

  messagesDiv.appendChild(messageDiv);
  messagesDiv.scrollTop = messagesDiv.scrollHeight;

  return messageDiv;
}

function updateStats(agentType, data) {
  const statsDiv = document.getElementById(`${agentType}Stats`);

  if (agentType === "custom") {
    statsDiv.innerHTML = `
            <span class="stat">Tokens: <strong>${customTotalTokens}</strong></span>
            <span class="stat">Docs: <strong>${data.documents_fetched || 0}</strong></span>
            <span class="stat">Fetch: <strong>${(data.fetch_time || 0).toFixed(2)}s</strong></span>
        `;
  } else {
    statsDiv.innerHTML = `
            <span class="stat">Tokens: <strong>${mcpTotalTokens}</strong></span>
            <span class="stat">Tools: <strong>${data.tool_calls || 0}</strong></span>
            <span class="stat">Docs: <strong>${data.documents_fetched || 0}</strong></span>
        `;
  }
}

function updateComparison() {
  document.getElementById("totalMessages").textContent = messageCount;

  const diff = customTotalTokens - mcpTotalTokens;
  const diffEl = document.getElementById("tokenDiff");

  if (diff > 0) {
    diffEl.textContent = `MCP saved ${diff} tokens (${((diff / customTotalTokens) * 100).toFixed(1)}%)`;
    diffEl.style.color = "#00c853";
  } else if (diff < 0) {
    diffEl.textContent = `Custom saved ${Math.abs(diff)} tokens`;
    diffEl.style.color = "#ff6b6b";
  } else {
    diffEl.textContent = "Equal usage";
    diffEl.style.color = "#666";
  }
}

async function clearChat(agentType) {
  await fetch(`/clear/${agentType}`, { method: "POST" });

  const messagesDiv = document.getElementById(`${agentType}Messages`);
  const agentName = agentType === "custom" ? "Custom Agent" : "MCP Agent";
  const description =
    agentType === "custom"
      ? "I pre-fetch all relevant documents before responding."
      : "I search for information only when needed.";

  messagesDiv.innerHTML = `
        <div class="message bot-message">
            <div class="message-content">
                <strong>${agentName}:</strong> Hello! ${description} Ask me anything!
            </div>
        </div>
    `;

  // Reset stats
  if (agentType === "custom") {
    customTotalTokens = 0;
  } else {
    mcpTotalTokens = 0;
  }

  updateStats(agentType, {
    tokens: 0,
    documents_fetched: 0,
    tool_calls: 0,
    fetch_time: 0,
  });
  updateComparison();
}

function handleKeyPress(event) {
  if (event.key === "Enter") {
    sendMessage();
  }
}

// View Toggle Functions
function showBoth() {
  document.querySelector(".chat-grid").classList.remove("single-view");
  document
    .querySelectorAll(".agent-container")
    .forEach((el) => el.classList.remove("hidden"));

  // Update button states
  updateToggleButtons("btnBoth");
}

function showCustomOnly() {
  document.querySelector(".chat-grid").classList.add("single-view");
  document
    .querySelector(".agent-container:first-child")
    .classList.remove("hidden");
  document.querySelector(".agent-container:last-child").classList.add("hidden");

  // Update button states
  updateToggleButtons("btnCustom");
}

function showAgenticOnly() {
  document.querySelector(".chat-grid").classList.add("single-view");
  document
    .querySelector(".agent-container:first-child")
    .classList.add("hidden");
  document
    .querySelector(".agent-container:last-child")
    .classList.remove("hidden");

  // Update button states
  updateToggleButtons("btnAgentic");
}

function updateToggleButtons(activeId) {
  // Remove active class from all buttons
  document.querySelectorAll(".toggle-btn").forEach((btn) => {
    btn.classList.remove("active");
  });

  // Add active class to clicked button
  document.getElementById(activeId).classList.add("active");
}

// Keyboard shortcuts (optional bonus)
document.addEventListener("keydown", function (e) {
  // Press '1' for both, '2' for custom, '3' for agentic
  if (e.key === "1") showBoth();
  if (e.key === "2") showCustomOnly();
  if (e.key === "3") showAgenticOnly();
});
