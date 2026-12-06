(function () {
  "use strict";

  var pageRole = document.body.getAttribute("data-page") === "admin-dashboard"
    ? "admin"
    : "student";
  var tokenKey = pageRole === "admin"
    ? "ccirs_token_admin"
    : "ccirs_token_student";
  var token =
    localStorage.getItem("ccirs_token") || localStorage.getItem(tokenKey);

  if (!token) return;

  var hostname = window.location.hostname;
  var localHost = hostname === "localhost" || hostname === "127.0.0.1";
  var apiBase = window.CCIRS_API_BASE_URL ||
    (localHost
      ? window.location.protocol + "//" + hostname + ":8000"
      : "https://ccirs-backend.vercel.app");
  var history = [];
  var maxHistory = 10;

  var toggle = document.createElement("button");
  toggle.className = "ccirs-chat-toggle";
  toggle.type = "button";
  toggle.textContent = "Chat";
  toggle.setAttribute("aria-label", "Open CCIRS AI assistant");
  toggle.setAttribute("aria-expanded", "false");

  var panel = document.createElement("section");
  panel.className = "ccirs-chat-panel";
  panel.hidden = true;
  panel.setAttribute("aria-label", "CCIRS AI assistant");

  var header = document.createElement("header");
  header.className = "ccirs-chat-header";
  var headingGroup = document.createElement("div");
  var title = document.createElement("h2");
  title.className = "ccirs-chat-title";
  title.textContent = "CCIRS Assistant";
  var disclosure = document.createElement("p");
  disclosure.className = "ccirs-chat-disclosure";
  disclosure.textContent =
    "Read-only. Recent complaint summaries or admin statistics may be sent to Groq (external AI).";
  headingGroup.append(title, disclosure);

  var close = document.createElement("button");
  close.className = "ccirs-chat-close";
  close.type = "button";
  close.textContent = "×";
  close.setAttribute("aria-label", "Close assistant");
  header.append(headingGroup, close);

  var messages = document.createElement("div");
  messages.className = "ccirs-chat-messages";
  messages.setAttribute("role", "log");
  messages.setAttribute("aria-live", "polite");
  messages.setAttribute("aria-relevant", "additions");

  var form = document.createElement("form");
  form.className = "ccirs-chat-form";
  var input = document.createElement("textarea");
  input.className = "ccirs-chat-input";
  input.rows = 2;
  input.maxLength = 1000;
  input.placeholder = "Ask about CCIRS or your complaints...";
  input.setAttribute("aria-label", "Message the CCIRS assistant");
  var sendButton = document.createElement("button");
  sendButton.className = "ccirs-chat-send";
  sendButton.type = "submit";
  sendButton.textContent = "Send";
  form.append(input, sendButton);
  panel.append(header, messages, form);
  document.body.append(toggle, panel);

  function addMessage(role, text) {
    var message = document.createElement("div");
    message.className = "ccirs-chat-message ccirs-chat-message-" + role;
    message.textContent = text;
    messages.appendChild(message);
    messages.scrollTop = messages.scrollHeight;
    return message;
  }

  function openPanel() {
    panel.hidden = false;
    toggle.setAttribute("aria-expanded", "true");
    input.focus();
  }

  function closePanel() {
    panel.hidden = true;
    toggle.setAttribute("aria-expanded", "false");
    toggle.focus();
  }

  toggle.addEventListener("click", openPanel);
  close.addEventListener("click", closePanel);

  async function sendMessage(message) {
    var pending = addMessage("assistant", "Thinking...");
    sendButton.disabled = true;
    input.disabled = true;

    try {
      var response = await fetch(apiBase + "/chat", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: "Bearer " + token,
        },
        body: JSON.stringify({
          message: message,
          history: history.slice(-maxHistory),
        }),
      });

      pending.remove();

      if (response.status === 401) {
        localStorage.removeItem(tokenKey);
        localStorage.removeItem("ccirs_token");
        localStorage.removeItem("ccirs_role");
        addMessage("assistant", "Your session expired. Please sign in again.");
        window.location.href = pageRole === "admin"
          ? "admin-login.html"
          : "login.html";
        return;
      }
      if (response.status === 429) {
        addMessage("assistant", "Too many chat requests. Please wait a moment and try again.");
        return;
      }
      if (response.status === 503) {
        addMessage("assistant", "The AI assistant is not configured yet. Please contact the project administrator.");
        return;
      }
      if (!response.ok) {
        addMessage("assistant", "The assistant is temporarily unavailable. Please try again.");
        return;
      }

      var data = await response.json();
      if (!data || typeof data.reply !== "string" || !data.reply.trim()) {
        addMessage("assistant", "The assistant returned an invalid response.");
        return;
      }

      addMessage("assistant", data.reply);
      history.push(
        { role: "user", content: message },
        { role: "assistant", content: data.reply }
      );
      history = history.slice(-maxHistory);
    } catch (error) {
      pending.remove();
      input.value = input.value || message;
      addMessage("assistant", "Could not reach the assistant. Check your connection and try again.");
    } finally {
      sendButton.disabled = false;
      input.disabled = false;
      input.focus();
    }
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    var message = input.value.trim();
    if (!message || sendButton.disabled) return;
    input.value = "";
    sendMessage(message);
  });

  input.addEventListener("keydown", function (event) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      form.requestSubmit();
    }
  });
})();
