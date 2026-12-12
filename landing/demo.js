(() => {
  const IMPORTANT_KEYWORDS = [
    "project", "memory", "usb", "sandisk", "idea", "ai", "model",
    "lm studio", "qwen", "ollama", "qdrant", "redis", "backend",
    "local model", "hippocampai", "encrypt", "prefer", "deploy"
  ];

  const turns = [
    { text: "Keep BrainVault exports encrypted with Fernet on SanDisk USB storage.", importance: 8 },
    { text: "What time is the meeting today?", importance: 3 },
    { text: "We run Qdrant for hybrid vector search and Redis for short-term chat turns.", importance: 9 },
    { text: "Local inference uses LM Studio or Ollama qwen models when offline.", importance: 7 },
    { text: "Did you commit the latest config?", importance: 2 },
    { text: "Deploy HippocampAI FastAPI backend with BGE-small embeddings on port 8000.", importance: 8 }
  ];

  let activeMemories = [];
  let encryptedBlobText = "";

  const turnList = document.getElementById("turn-list");
  const gateCount = document.getElementById("gate-count");
  const gateForm = document.getElementById("gate-form");
  const turnInput = document.getElementById("turn-input");

  const passphraseInput = document.getElementById("passphrase-input");
  const restorePassInput = document.getElementById("restore-pass-input");
  const encryptBtn = document.getElementById("encrypt-btn");
  const wipeBtn = document.getElementById("wipe-btn");
  const downloadBtn = document.getElementById("download-btn");
  const wrongKeyBtn = document.getElementById("wrong-key-btn");
  const restoreBtn = document.getElementById("restore-btn");
  const cipherBox = document.getElementById("cipher-box");
  const vaultStatus = document.getElementById("vault-status");
  const restoreNote = document.getElementById("restore-note");

  const recallForm = document.getElementById("recall-form");
  const recallInput = document.getElementById("recall-input");
  const recallList = document.getElementById("recall-list");

  const installTabs = document.querySelectorAll(".install-tabs .tab");
  const installCode = document.getElementById("install-code");
  const installCaption = document.getElementById("install-caption");
  const copyInstallBtn = document.getElementById("copy-install-btn");

  const INSTALL_PATHS = {
    "demo-cli": {
      code: [
        "git clone https://github.com/boss477/HippocampAI.git",
        "cd HippocampAI",
        "python -m venv .venv && source .venv/bin/activate",
        "pip install cryptography requests",
        "python demo_brainvault.py",
        "# Or write straight to a USB drive:",
        "python demo_brainvault.py --vault-dir /Volumes/SANDISK/BrainVault"
      ].join("\n"),
      caption: "Zero-infrastructure CLI demo — tested on macOS, Linux, and Windows (use D:\\BrainVault)."
    },
    "full-stack": {
      code: [
        "git clone https://github.com/boss477/HippocampAI.git && cd HippocampAI",
        "docker run -d -p 6333:6333 qdrant/qdrant",
        "docker run -d -p 6379:6379 redis:7",
        "cp .env.example .env && pip install -e \".[saas]\"",
        "uvicorn hippocampai.api.app:socket_app --host 0.0.0.0 --port 8000",
        "# In another terminal (Gradio chat + USB vault export):",
        "pip install gradio cryptography matplotlib psutil && python chat_ui.py"
      ].join("\n"),
      caption: "Full engine + Brain Chat UI + encrypted USB export/restore."
    },
    "sdk-only": {
      code: [
        "# Core upstream HippocampAI engine (without BrainVault USB scripts):",
        "pip install \"hippocampai[saas]\"",
        "",
        "from hippocampai import MemoryClient",
        "client = MemoryClient(qdrant_url=\"http://localhost:6333\")",
        "client.remember(\"Prefer local Qdrant + USB backups\", user_id=\"alice\", type=\"preference\")",
        "print(client.recall(\"backups\", user_id=\"alice\")[0].memory.text)"
      ].join("\n"),
      caption: "Upstream PyPI package by Rex Divakar (requires a running Qdrant server on port 6333)."
    }
  };

  function shouldStoreMemory(text) {
    const normalized = text.trim().toLowerCase();
    if (!normalized || normalized.endsWith("?")) return false;
    return IMPORTANT_KEYWORDS.some((kw) => normalized.includes(kw));
  }

  function renderTurns() {
    let stored = 0;
    let skipped = 0;
    turnList.textContent = "";
    turns.forEach((turn) => {
      const keep = shouldStoreMemory(turn.text);
      if (keep) stored += 1;
      else skipped += 1;

      const li = document.createElement("li");
      const tag = document.createElement("span");
      tag.className = keep ? "tag-store" : "tag-skip";
      tag.textContent = keep ? "STORE" : "SKIP";
      const body = document.createElement("span");
      body.textContent = turn.text;
      li.append(tag, body);
      turnList.appendChild(li);
    });
    gateCount.textContent = `${stored} stored · ${skipped} skipped`;
  }

  function tokenize(text) {
    return new Set((text.toLowerCase().match(/[a-z0-9]+/g) || []));
  }

  function renderRecall(query) {
    recallList.textContent = "";
    if (!activeMemories.length) {
      const li = document.createElement("li");
      li.innerHTML = "<span class=\"tag-skip\">EMPTY</span><span>Runtime memory is wiped. Restore from the encrypted vault first.</span>";
      recallList.appendChild(li);
      return;
    }

    const qTokens = tokenize(query);
    const hits = activeMemories
      .map((mem) => {
        const mTokens = tokenize(mem.text);
        let overlap = 0;
        qTokens.forEach((tok) => {
          if (mTokens.has(tok)) overlap += 1;
        });
        if (!overlap) return null;
        const lexical = overlap / Math.max(qTokens.size, 1);
        const importanceBoost = (mem.importance || 6) / 10;
        const score = +(0.75 * lexical + 0.25 * importanceBoost).toFixed(3);
        return score >= 0.2 ? { mem, score } : null;
      })
      .filter(Boolean)
      .sort((a, b) => b.score - a.score)
      .slice(0, 3);

    if (!hits.length) {
      const li = document.createElement("li");
      li.innerHTML = "<span class=\"tag-skip\">NO HIT</span><span>No restored memories crossed threshold 0.200 for this query.</span>";
      recallList.appendChild(li);
      return;
    }

    hits.forEach((hit) => {
      const li = document.createElement("li");
      const score = document.createElement("span");
      score.className = "tag-score";
      score.textContent = `score ${hit.score.toFixed(3)}`;
      const text = document.createElement("span");
      text.textContent = hit.mem.text;
      li.append(score, text);
      recallList.appendChild(li);
    });
  }

  function toB64(bytes) {
    let bin = "";
    bytes.forEach((b) => { bin += String.fromCharCode(b); });
    return btoa(bin);
  }

  function fromB64(str) {
    const bin = atob(str);
    const arr = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i += 1) arr[i] = bin.charCodeAt(i);
    return arr;
  }

  async function deriveAesKey(passphrase, salt) {
    const enc = new TextEncoder();
    const keyMaterial = await crypto.subtle.importKey(
      "raw",
      enc.encode(passphrase),
      "PBKDF2",
      false,
      ["deriveKey"]
    );
    return crypto.subtle.deriveKey(
      { name: "PBKDF2", salt, iterations: 120000, hash: "SHA-256" },
      keyMaterial,
      { name: "AES-GCM", length: 256 },
      false,
      ["encrypt", "decrypt"]
    );
  }

  async function encryptVault() {
    const pass = passphraseInput.value.trim();
    if (!pass) {
      restoreNote.className = "restore-note is-err";
      restoreNote.textContent = "Enter a passphrase before encrypting.";
      return;
    }
    const accepted = turns.filter((t) => shouldStoreMemory(t.text));
    activeMemories = accepted.map((t) => ({ ...t }));

    const salt = crypto.getRandomValues(new Uint8Array(16));
    const iv = crypto.getRandomValues(new Uint8Array(12));
    const key = await deriveAesKey(pass, salt);
    const payload = new TextEncoder().encode(JSON.stringify(accepted, null, 2));
    const cipherBuf = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, key, payload);
    const cipherBytes = new Uint8Array(cipherBuf);

    encryptedBlobText = `BV-WEB1:${toB64(salt)}:${toB64(iv)}:${toB64(cipherBytes)}`;
    cipherBox.textContent = `${encryptedBlobText.slice(0, 140)}... (${encryptedBlobText.length} chars, ${accepted.length} memories sealed)`;

    vaultStatus.className = "badge badge--ok";
    vaultStatus.textContent = `Sealed (${accepted.length} memories)`;
    wipeBtn.disabled = false;
    downloadBtn.disabled = false;
    wrongKeyBtn.disabled = false;
    restoreBtn.disabled = false;
    restoreNote.className = "restore-note is-ok";
    restoreNote.textContent = "Encrypted snapshot written in memory. Now click 'Wipe memory' to simulate switching machines.";
    renderRecall(recallInput.value);
  }

  async function decryptVaultWith(pass) {
    const parts = encryptedBlobText.split(":");
    if (parts.length !== 4 || parts[0] !== "BV-WEB1") throw new Error("Unsupported envelope");
    const salt = fromB64(parts[1]);
    const iv = fromB64(parts[2]);
    const cipher = fromB64(parts[3]);
    const key = await deriveAesKey(pass, salt);
    const plainBuf = await crypto.subtle.decrypt({ name: "AES-GCM", iv }, key, cipher);
    return JSON.parse(new TextDecoder().decode(plainBuf));
  }

  gateForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const val = turnInput.value.trim();
    if (!val) return;
    turns.unshift({ text: val, importance: 8 });
    turnInput.value = "";
    renderTurns();
  });

  encryptBtn.addEventListener("click", () => { encryptVault(); });

  wipeBtn.addEventListener("click", () => {
    activeMemories = [];
    vaultStatus.className = "badge";
    vaultStatus.textContent = "Runtime wiped (only .enc remains)";
    restoreNote.className = "restore-note";
    restoreNote.textContent = "In-memory store cleared. Recall will fail until you restore from the .enc blob.";
    renderRecall(recallInput.value);
  });

  wrongKeyBtn.addEventListener("click", async () => {
    try {
      await decryptVaultWith("wrong-passphrase-123");
    } catch {
      restoreNote.className = "restore-note is-err";
      restoreNote.textContent = "Bad passphrase rejected: AES-GCM authentication tag failed (ciphertext untouched).";
    }
  });

  restoreBtn.addEventListener("click", async () => {
    try {
      const restored = await decryptVaultWith(restorePassInput.value.trim());
      activeMemories = restored;
      vaultStatus.className = "badge badge--ok";
      vaultStatus.textContent = `Restored (${restored.length} memories)`;
      restoreNote.className = "restore-note is-ok";
      restoreNote.textContent = `Decrypted ${restored.length} memories back into runtime recall.`;
      renderRecall(recallInput.value);
    } catch {
      restoreNote.className = "restore-note is-err";
      restoreNote.textContent = "Restore failed: passphrase mismatch or corrupted vault envelope.";
    }
  });

  downloadBtn.addEventListener("click", () => {
    if (!encryptedBlobText) return;
    const blob = new Blob([encryptedBlobText], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "memory_export_web_demo.enc";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  });

  recallForm.addEventListener("submit", (e) => {
    e.preventDefault();
    renderRecall(recallInput.value);
  });

  document.querySelectorAll(".chips .chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      recallInput.value = chip.dataset.query || "";
      renderRecall(recallInput.value);
    });
  });

  installTabs.forEach((tab) => {
    tab.addEventListener("click", () => {
      const target = tab.dataset.tab;
      const spec = INSTALL_PATHS[target];
      if (!spec) return;
      installTabs.forEach((t) => {
        const active = t === tab;
        t.classList.toggle("is-active", active);
        t.setAttribute("aria-selected", active ? "true" : "false");
      });
      installCode.textContent = spec.code;
      installCaption.textContent = spec.caption;
      copyInstallBtn.textContent = "Copy commands";
    });
  });

  copyInstallBtn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(installCode.textContent || "");
      copyInstallBtn.textContent = "Copied!";
      setTimeout(() => { copyInstallBtn.textContent = "Copy commands"; }, 1800);
    } catch {
      copyInstallBtn.textContent = "Select & copy code";
    }
  });

  activeMemories = turns.filter((t) => shouldStoreMemory(t.text)).map((t) => ({ ...t }));
  renderTurns();
  renderRecall(recallInput.value);
})();
