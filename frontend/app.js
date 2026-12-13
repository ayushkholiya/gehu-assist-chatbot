const messagesEl = document.getElementById("messages");
const chatForm = document.getElementById("chatForm");
const chatInput = document.getElementById("chatInput");
const sendBtn = document.getElementById("sendBtn");
const clearChatBtn = document.getElementById("clearChatBtn");
const engineStatus = document.getElementById("engineStatus");
const apiKeyInput = document.getElementById("apiKeyInput");
const saveKeyBtn = document.getElementById("saveKeyBtn");

const kbCountBadge = document.getElementById("kbCountBadge");
const kbListEl = document.getElementById("kbList");
const kbSearchEl = document.getElementById("kbSearch");

let chatHistory = [];
let allEntries = [];
let pyqTreeCache = null;

apiKeyInput.value = localStorage.getItem("gehu_gemini_key") || "";

async function getPyqTree() {
  if (pyqTreeCache) return pyqTreeCache;
  const res = await fetch("/api/pyqs/tree");
  const data = await res.json();
  pyqTreeCache = data.tree || {};
  return pyqTreeCache;
}

function isGeneralPyqRequest(text) {
  const lower = text.toLowerCase();
  return /\b(pyq|pyqs|previous year|question paper|question papers)\b/.test(lower);
}

function getYearsForCourse(semesters) {
  const semNums = semesters
    .map((s) => {
      const m = s.match(/sem\s*(\d+)/i);
      return m ? { sem: s, num: parseInt(m[1], 10) } : null;
    })
    .filter(Boolean);

  if (semNums.length === 0) return null;

  const yearMap = new Map();
  semNums.forEach(({ sem, num }) => {
    const yr = Math.ceil(num / 2);
    if (!yearMap.has(yr)) yearMap.set(yr, []);
    yearMap.get(yr).push(sem);
  });

  const ordinals = { 1: "1st Year", 2: "2nd Year", 3: "3rd Year", 4: "4th Year", 5: "5th Year" };
  return Array.from(yearMap.entries())
    .sort((a, b) => a[0] - b[0])
    .map(([yr, sems]) => ({
      label: `${ordinals[yr] || `Year ${yr}`} (${sems.join(", ")})`,
      semesters: sems.sort(),
    }));
}

async function startPyqWizard() {
  const tree = await getPyqTree();
  const courses = Object.keys(tree).sort();

  const wrapper = await streamBotMessage(
    "Sure! Which **course's PYQs** do you want? Please select a course below:"
  );
  const bubble = wrapper.querySelector(".bubble");
  const opts = document.createElement("div");
  opts.className = "wizard-options";

  courses.forEach((course) => {
    const btn = document.createElement("button");
    btn.className = "wizard-btn";
    btn.textContent = course;
    btn.addEventListener("click", () => {
      opts.querySelectorAll("button").forEach((b) => (b.disabled = true));
      handlePyqCourseSelect(course, tree[course]);
    });
    opts.appendChild(btn);
  });

  bubble.appendChild(opts);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

async function handlePyqCourseSelect(course, courseData) {
  appendMessage("user", course);
  const keys = Object.keys(courseData).sort();

  // Check if keys have branch prefixes like "Cse · Sem 3"
  const hasBranches = keys.some((k) => k.includes(" · "));
  if (hasBranches) {
    const branchMap = new Map();
    keys.forEach((k) => {
      const [branch] = k.split(" · ");
      if (!branchMap.has(branch)) branchMap.set(branch, []);
      branchMap.get(branch).push(k);
    });

    const wrapper = await streamBotMessage(
      `Great, **${course}**! Which **branch / year** do you want?`
    );
    const bubble = wrapper.querySelector(".bubble");
    const opts = document.createElement("div");
    opts.className = "wizard-options";

    Array.from(branchMap.entries()).forEach(([branch, branchKeys]) => {
      const btn = document.createElement("button");
      btn.className = "wizard-btn";
      btn.textContent = branch;
      btn.addEventListener("click", async () => {
        opts.querySelectorAll("button").forEach((b) => (b.disabled = true));
        appendMessage("user", branch);
        const years = getYearsForCourse(branchKeys);
        if (!years || years.length <= 1) {
          await showSemesterBoxes(course, branchKeys, courseData);
        } else {
          await askYearStep(`${course} (${branch})`, years, courseData);
        }
      });
      opts.appendChild(btn);
    });

    bubble.appendChild(opts);
    messagesEl.scrollTop = messagesEl.scrollHeight;
    return;
  }

  const years = getYearsForCourse(keys);
  if (!years) {
    await showSemesterBoxes(course, keys, courseData);
    return;
  }
  await askYearStep(course, years, courseData);
}

async function askYearStep(label, years, courseData) {
  const wrapper = await streamBotMessage(
    `Which **year** of **${label}** do you want?`
  );
  const bubble = wrapper.querySelector(".bubble");
  const opts = document.createElement("div");
  opts.className = "wizard-options";

  years.forEach((yr) => {
    const btn = document.createElement("button");
    btn.className = "wizard-btn";
    btn.textContent = yr.label;
    btn.addEventListener("click", async () => {
      opts.querySelectorAll("button").forEach((b) => (b.disabled = true));
      appendMessage("user", yr.label);
      await showSemesterBoxes(label, yr.semesters, courseData);
    });
    opts.appendChild(btn);
  });

  bubble.appendChild(opts);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

async function showSemesterBoxes(course, semesters, courseData) {
  const wrapper = await streamBotMessage(
    `Select a **semester folder** for **${course}** to open all subject PYQs:`
  );
  const bubble = wrapper.querySelector(".bubble");
  const opts = document.createElement("div");
  opts.className = "wizard-options";

  semesters.forEach((sem) => {
    const subjCount = Object.keys(courseData[sem] || {}).length;
    const box = document.createElement("button");
    box.className = "sem-box";
    box.innerHTML = `📁 <span>${escapeHtml(sem)}</span> <small style="opacity:0.8">(${subjCount} subjects)</small>`;
    box.addEventListener("click", () => {
      opts.querySelectorAll("button").forEach((b) => (b.disabled = true));
      openSemesterFolder(course, sem, courseData[sem] || {});
    });
    opts.appendChild(box);
  });

  bubble.appendChild(opts);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

async function openSemesterFolder(course, sem, subjectsMap) {
  appendMessage("user", `Open ${course} - ${sem}`);
  const subjects = Object.keys(subjectsMap).sort();

  const wrapper = await streamBotMessage(
    `📂 **${course} · ${sem}** — Found **${subjects.length} subject(s)** with PYQs:`
  );
  const bubble = wrapper.querySelector(".bubble");

  subjects.forEach((subj) => {
    const group = document.createElement("div");
    group.className = "pyq-subject-group";
    const files = subjectsMap[subj] || [];
    const listItems = files
      .map(
        (f) =>
          `<li><a href="${escapeHtml(f.url)}" target="_blank" rel="noopener" style="color:#38bdf8">${escapeHtml(f.file_name)}</a></li>`
      )
      .join("");
    group.innerHTML = `<h4>${escapeHtml(subj)} (${files.length})</h4><ul>${listItems}</ul>`;
    bubble.appendChild(group);
  });

  bubble.appendChild(
    buildSourcesBox(
      [{ category: "PYQs & Question Papers", title: `${course} · ${sem}` }],
      "local-rag"
    )
  );
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function escapeHtml(str) {
  return str
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function formatText(raw) {
  let html = escapeHtml(raw);
  html = html.replace(/^### (.*)$/gm, "<h3>$1</h3>");
  html = html.replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>");
  html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
  html = html.replace(/(https?:\/\/[^\s<]+)/g, '<a href="$1" target="_blank" rel="noopener" style="color:#38bdf8">$1</a>');
  const lines = html.split("\n");
  let out = [];
  let inList = false;
  for (const line of lines) {
    const trimmed = line.trim();
    if (trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
      if (!inList) {
        out.push("<ul>");
        inList = true;
      }
      out.push(`<li>${trimmed.slice(2)}</li>`);
    } else {
      if (inList) {
        out.push("</ul>");
        inList = false;
      }
      if (trimmed.startsWith("<h3>")) {
        out.push(trimmed);
      } else if (trimmed) {
        out.push(`<p>${trimmed}</p>`);
      }
    }
  }
  if (inList) out.push("</ul>");
  return out.join("");
}

function buildSourcesBox(sources, mode) {
  const srcDiv = document.createElement("div");
  srcDiv.className = "sources-box";
  const modeLabel = mode === "gemini" ? "✨ Gemini RAG" : "⚡ Local RAG";
  srcDiv.innerHTML = `<span class="source-tag">${modeLabel}</span>`;
  sources.forEach((s) => {
    const tag = document.createElement("span");
    tag.className = "source-tag";
    tag.textContent = `${s.category}: ${s.title}`;
    srcDiv.appendChild(tag);
  });
  return srcDiv;
}

function appendMessage(role, text, sources = [], mode = "") {
  const wrapper = document.createElement("div");
  wrapper.className = `message ${role}`;

  const avatar = document.createElement("div");
  avatar.className = "avatar";
  avatar.textContent = role === "user" ? "YOU" : "GE";

  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.innerHTML = role === "user" ? `<p>${escapeHtml(text)}</p>` : formatText(text);

  if (role === "bot" && sources.length > 0) {
    bubble.appendChild(buildSourcesBox(sources, mode));
  }

  wrapper.appendChild(avatar);
  wrapper.appendChild(bubble);
  messagesEl.appendChild(wrapper);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return wrapper;
}

async function streamBotMessage(text, sources = [], mode = "", suggestions = []) {
  const wrapper = document.createElement("div");
  wrapper.className = "message bot";

  const avatar = document.createElement("div");
  avatar.className = "avatar";
  avatar.textContent = "GE";

  const bubble = document.createElement("div");
  bubble.className = "bubble";

  wrapper.appendChild(avatar);
  wrapper.appendChild(bubble);
  messagesEl.appendChild(wrapper);

  const tokens = text.match(/\S+\s*/g) || [text];
  const delay = tokens.length > 150 ? 15 : 28;
  let current = "";

  for (let i = 0; i < tokens.length; i += 1) {
    current += tokens[i];
    bubble.innerHTML = `${formatText(current)}<span class="typing-cursor" aria-hidden="true"></span>`;
    messagesEl.scrollTop = messagesEl.scrollHeight;
    await new Promise((r) => setTimeout(r, delay));
  }

  bubble.innerHTML = formatText(text);
  if (sources.length > 0) {
    bubble.appendChild(buildSourcesBox(sources, mode));
  }
  if (suggestions && suggestions.length > 0) {
    const fDiv = document.createElement("div");
    fDiv.className = "followup-chips";
    suggestions.forEach((label) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "followup-chip";
      btn.textContent = label;
      btn.addEventListener("click", () => sendQuestion(label));
      fDiv.appendChild(btn);
    });
    bubble.appendChild(fDiv);
  }
  messagesEl.scrollTop = messagesEl.scrollHeight;
  speakText(text);
  return wrapper;
}

const voiceToggleBtn = document.getElementById("voiceToggleBtn");
const cornerSpeakerBtn = document.getElementById("cornerSpeakerBtn");
const micBtn = document.getElementById("micBtn");
let voiceEnabled = localStorage.getItem("gehu_voice") === "on";

function updateVoiceIcon() {
  const icon = voiceEnabled ? "🔊" : "🔇";
  const label = voiceEnabled ? "Voice replies: On" : "Voice replies: Off";
  if (voiceToggleBtn) {
    voiceToggleBtn.textContent = icon;
    voiceToggleBtn.title = label;
  }
  if (cornerSpeakerBtn) {
    cornerSpeakerBtn.textContent = icon;
    cornerSpeakerBtn.title = label;
  }
}
updateVoiceIcon();

function toggleVoiceReplies() {
  voiceEnabled = !voiceEnabled;
  localStorage.setItem("gehu_voice", voiceEnabled ? "on" : "off");
  updateVoiceIcon();
  if (!voiceEnabled && "speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
}

if (voiceToggleBtn) voiceToggleBtn.addEventListener("click", toggleVoiceReplies);
if (cornerSpeakerBtn) cornerSpeakerBtn.addEventListener("click", toggleVoiceReplies);

function speakText(raw) {
  if (!voiceEnabled || !("speechSynthesis" in window)) return;
  const plain = raw
    .replace(/https?:\/\/\S+/g, "")
    .replace(/[#*_`>~]/g, "")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, 420);
  if (!plain) return;
  window.speechSynthesis.cancel();
  const utter = new SpeechSynthesisUtterance(plain);
  utter.lang = "en-IN";
  utter.rate = 1.02;
  window.speechSynthesis.speak(utter);
}

const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
if (micBtn) {
  if (!SpeechRec) {
    micBtn.addEventListener("click", () => {
      appendMessage(
        "bot",
        "Voice mic isn't supported in this browser window. Open **https://gehu-assist-chatbot.onrender.com** in **Chrome, Edge, or Safari** to talk with your mic! (Speaker replies `🔊` work right here.)"
      );
    });
  } else {
    const recognition = new SpeechRec();
    recognition.lang = "en-IN";
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;

    let listening = false;
    micBtn.addEventListener("click", () => {
      if (listening) {
        recognition.stop();
        return;
      }
      try {
        recognition.start();
      } catch {
        // Ignore if already started
      }
    });

    recognition.onstart = () => {
      listening = true;
      micBtn.classList.add("listening");
    };
    recognition.onend = () => {
      listening = false;
      micBtn.classList.remove("listening");
    };
    recognition.onerror = () => {
      listening = false;
      micBtn.classList.remove("listening");
    };
    recognition.onresult = (event) => {
      const transcript = event.results?.[0]?.[0]?.transcript || "";
      if (transcript.trim()) {
        chatInput.value = transcript;
        sendQuestion(transcript);
      }
    };
  }
}

async function sendQuestion(question) {
  const text = question.trim();
  if (!text) return;

  appendMessage("user", text);
  chatHistory.push({ role: "user", content: text });
  chatInput.value = "";
  sendBtn.disabled = true;

  if (isGeneralPyqRequest(text)) {
    try {
      await startPyqWizard();
    } catch (err) {
      appendMessage("bot", `Could not load PYQ archive: ${err.message}`);
    } finally {
      sendBtn.disabled = false;
      if (!isMobileViewport()) chatInput.focus();
    }
    return;
  }

  const typing = appendMessage("bot", "Searching GEHU Dehradun knowledge base...");

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: text,
        history: chatHistory.slice(-8),
        api_key: apiKeyInput.value.trim() || null,
      }),
    });
    const data = await res.json();
    typing.remove();
    const answer = data.answer || "Sorry, I could not generate an answer.";
    await streamBotMessage(answer, data.sources || [], data.mode || "", data.suggestions || []);
    chatHistory.push({ role: "assistant", content: answer });
  } catch (err) {
    typing.remove();
    appendMessage("bot", `Connection error: ${err.message}`);
  } finally {
    sendBtn.disabled = false;
    if (!isMobileViewport()) chatInput.focus();
  }
}

chatForm.addEventListener("submit", (e) => {
  e.preventDefault();
  sendQuestion(chatInput.value);
});

clearChatBtn.addEventListener("click", () => {
  chatHistory = [];
  messagesEl.innerHTML = "";
  appendMessage("bot", "Chat cleared! Ask me anything about **GEHU Dehradun (Clement Town)**.");
});

const sidebarEl = document.getElementById("sidebar");
const sidebarBackdropEl = document.getElementById("sidebarBackdrop");
const closeSidebarBtn = document.getElementById("closeSidebarBtn");
const isMobileViewport = () => window.matchMedia("(max-width: 860px)").matches;

function applyTheme(theme) {
  const isDark = theme === "dark";
  document.documentElement.setAttribute("data-theme", isDark ? "dark" : "light");
  localStorage.setItem("gehu_theme", isDark ? "dark" : "light");
  document.querySelectorAll(".theme-toggle").forEach((btn) => {
    btn.textContent = isDark ? "☀️" : "🌙";
  });
  const metaTheme = document.querySelector('meta[name="theme-color"]');
  if (metaTheme) metaTheme.setAttribute("content", isDark ? "#0f172a" : "#f4f6f9");
}

applyTheme(localStorage.getItem("gehu_theme") || "light");

document.querySelectorAll(".theme-toggle").forEach((btn) => {
  btn.addEventListener("click", () => {
    const current = document.documentElement.getAttribute("data-theme") || "light";
    applyTheme(current === "dark" ? "light" : "dark");
  });
});

function openSidebar() {
  if (!sidebarEl || !sidebarBackdropEl) return;
  sidebarEl.classList.add("open");
  sidebarBackdropEl.classList.add("open");
}

function closeSidebar() {
  if (!sidebarEl || !sidebarBackdropEl) return;
  sidebarEl.classList.remove("open");
  sidebarBackdropEl.classList.remove("open");
}

document.querySelectorAll(".menu-toggle-btn").forEach((btn) => {
  btn.addEventListener("click", openSidebar);
});
if (closeSidebarBtn) closeSidebarBtn.addEventListener("click", closeSidebar);
if (sidebarBackdropEl) sidebarBackdropEl.addEventListener("click", closeSidebar);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeSidebar();
});

document.querySelectorAll(".chip").forEach((btn) => {
  btn.addEventListener("click", () => {
    closeSidebar();
    switchTab("chat");
    sendQuestion(btn.dataset.q);
  });
});

function switchTab(tab) {
  document.querySelectorAll(".nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  document.getElementById("chatView").classList.toggle("active", tab === "chat");
  document.getElementById("kbView").classList.toggle("active", tab === "kb");
  closeSidebar();
  if (tab === "kb") loadKnowledge();
}

document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

saveKeyBtn.addEventListener("click", () => {
  localStorage.setItem("gehu_gemini_key", apiKeyInput.value.trim());
  refreshHealth();
});

async function refreshHealth() {
  try {
    const res = await fetch("/api/health");
    const data = await res.json();
    const hasKey = Boolean(apiKeyInput.value.trim()) || data.gemini_configured;
    engineStatus.textContent = hasKey
      ? `Gemini AI + RAG (${data.total_entries} docs)`
      : `Local RAG Active (${data.total_entries} docs)`;
  } catch {
    engineStatus.textContent = "Server offline";
  }
}

async function loadKnowledge() {
  const res = await fetch("/api/knowledge");
  const data = await res.json();
  allEntries = data.entries || [];
  kbCountBadge.textContent = `${allEntries.length} entries`;
  renderKnowledge();
}

function renderKnowledge() {
  const q = kbSearchEl.value.trim().toLowerCase();
  const filtered = allEntries.filter(
    (e) =>
      !q ||
      e.title.toLowerCase().includes(q) ||
      e.category.toLowerCase().includes(q) ||
      e.content.toLowerCase().includes(q)
  );

  kbListEl.innerHTML = "";
  if (filtered.length === 0) {
    kbListEl.innerHTML = `<p class="muted">No matching entries found.</p>`;
    return;
  }

  filtered.forEach((entry) => {
    const item = document.createElement("div");
    item.className = "kb-item";
    item.innerHTML = `
      <div>
        <h4>${escapeHtml(entry.title)}</h4>
        <div class="kb-meta">${escapeHtml(entry.category)} · ${escapeHtml(entry.source)}</div>
        <p>${escapeHtml(entry.content)}</p>
      </div>
      <button class="btn-delete" data-id="${escapeHtml(entry.id)}">Delete</button>
    `;
    item.querySelector(".btn-delete").addEventListener("click", async () => {
      await fetch(`/api/knowledge/${encodeURIComponent(entry.id)}`, { method: "DELETE" });
      await loadKnowledge();
      await refreshHealth();
    });
    kbListEl.appendChild(item);
  });
}

kbSearchEl.addEventListener("input", renderKnowledge);

document.getElementById("uploadForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const statusEl = document.getElementById("uploadStatus");
  statusEl.className = "form-status";
  statusEl.textContent = "Uploading and indexing...";

  const formData = new FormData();
  formData.append("file", document.getElementById("uploadFile").files[0]);
  formData.append("category", document.getElementById("uploadCategory").value || "Uploaded Document");

  const res = await fetch("/api/upload", { method: "POST", body: formData });
  const data = await res.json();
  if (!res.ok) {
    statusEl.className = "form-status error";
    statusEl.textContent = data.detail || "Upload failed";
    return;
  }
  statusEl.textContent = `Added ${data.added_count} chunk(s)! Total entries: ${data.total}`;
  e.target.reset();
  loadKnowledge();
  refreshHealth();
});

document.getElementById("urlForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const statusEl = document.getElementById("urlStatus");
  statusEl.className = "form-status";
  statusEl.textContent = "Fetching webpage...";

  const res = await fetch("/api/ingest-url", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      url: document.getElementById("ingestUrl").value.trim(),
      category: document.getElementById("ingestCategory").value.trim() || "GEHU Website",
    }),
  });
  const data = await res.json();
  if (!res.ok) {
    statusEl.className = "form-status error";
    statusEl.textContent = data.detail || "Import failed";
    return;
  }
  statusEl.textContent = `Imported "${data.title}" (${data.added_count} chunks)!`;
  e.target.reset();
  loadKnowledge();
  refreshHealth();
});

document.getElementById("customForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const statusEl = document.getElementById("customStatus");
  statusEl.className = "form-status";
  statusEl.textContent = "Saving...";

  const res = await fetch("/api/knowledge", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      title: document.getElementById("customTitle").value.trim(),
      category: document.getElementById("customCategory").value.trim(),
      content: document.getElementById("customContent").value.trim(),
      source: "Admin Entry",
    }),
  });
  const data = await res.json();
  if (!res.ok) {
    statusEl.className = "form-status error";
    statusEl.textContent = data.detail || "Save failed";
    return;
  }
  statusEl.textContent = `Saved! Total entries: ${data.total}`;
  e.target.reset();
  loadKnowledge();
  refreshHealth();
});

refreshHealth();
