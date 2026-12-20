const log = document.getElementById("log");
const form = document.getElementById("form");
const input = document.getElementById("input");
const send = document.getElementById("send");
let hint = document.getElementById("hint");

const labels = { rules: "regole", model: "modello locale", offline: "modello non raggiungibile" };
const voiceLabels = {
  disabled: "spenta",
  starting: "avvio…",
  listening: "in ascolto",
  thinking: "ha sentito",
  speaking: "parla",
  stopped: "ferma",
  error: "errore",
};
const voiceLabel = document.getElementById("voice");
const soundBtn = document.getElementById("sound");
const micBtn = document.getElementById("micBtn");
const micState = document.getElementById("micState");
const hudZone = document.getElementById("hudZone");
let lastWake = "";
let speakOn = false;

soundBtn.addEventListener("click", () => {
  speakOn = !speakOn;
  soundBtn.textContent = speakOn ? "🔊" : "🔇";
  soundBtn.title = speakOn ? "Risposte parlate: attive" : "Ripeti ad alta voce le risposte";
});

async function say(text) {
  if (!speakOn) return;
  try {
    const res = await fetch("/api/voice/say", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    if (!res.ok) throw new Error("HTTP " + res.status);
    const url = URL.createObjectURL(await res.blob());
    const audio = new Audio(url);
    audio.onended = () => URL.revokeObjectURL(url);
    await audio.play();
  } catch (err) {
    soundBtn.title = "Audio non disponibile: " + err.message;
  }
}

function add(text, cls, meta) {
  if (hint) hint.remove();
  const bubble = document.createElement("div");
  bubble.className = "msg " + cls;
  bubble.textContent = text;
  log.appendChild(bubble);
  if (meta) {
    const label = document.createElement("div");
    label.className = "meta";
    label.textContent = meta;
    log.appendChild(label);
  }
  log.scrollTop = log.scrollHeight;
}

async function ask(message) {
  add(message, "me");
  send.disabled = true;
  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message }),
    });
    if (!res.ok) throw new Error("HTTP " + res.status);
    const data = await res.json();
    add(data.reply, "nexus", labels[data.source] || data.source);
    if (data.audio) syncPlayer();
    say(data.reply);
  } catch (err) {
    add("Errore di comunicazione con il server: " + err.message, "nexus");
  } finally {
    send.disabled = false;
    input.focus();
  }
}

let playerEl = null;
let playerSrc = "";

async function syncPlayer() {
  try {
    const res = await fetch("/api/media/state");
    const state = await res.json();
    if (!state.url) return;
    if (!playerEl) {
      playerEl = document.createElement("audio");
      playerEl.controls = true;
      playerEl.style.width = "100%";
      playerEl.style.margin = "2px 0 6px";
      log.appendChild(playerEl);
    }
    if (playerSrc !== state.url) {
      playerSrc = state.url;
      playerEl.src = state.url;
      add("Ora in riproduzione: «" + state.title + "»", "nexus");
    }
    if (state.playing && playerEl.paused) playerEl.play().catch(() => {});
    if (!state.playing && !playerEl.paused) playerEl.pause();
    log.scrollTop = log.scrollHeight;
  } catch (_) {}
}

async function pollVoice() {
  try {
    const res = await fetch("/api/voice");
    const data = await res.json();
    const state = data.state || "stopped";
    voiceLabel.textContent = "voce: " + (voiceLabels[state] || state);
    voiceLabel.dataset.state = state;
    const parts = [];
    if (data.device) parts.push("microfono: " + data.device);
    parts.push(data.error || ("wake word: " + (data.wake_word || "nexus")));
    voiceLabel.title = parts.join(" · ");
    voiceError.hidden = !data.error;
    voiceError.textContent = data.error ? "Microfono non attivo: " + data.error : "";
    const raw = Number(data.level || 0);
    const quiet = ["error", "disabled", "stopped"].includes(state);
    voiceLevel.style.width = quiet
      ? "0%"
      : Math.min(100, Math.round(Math.sqrt(Math.max(0, raw)) * 260)) + "%";
    if (voiceInfo) {
      voiceInfo.textContent = data.error
        ? data.error
        : (voiceLabels[state] || state) + (data.device ? " · " + data.device : "");
    }
    const active = Boolean(data.active);
    micBtn.classList.toggle("on", active);
    micBtn.setAttribute("aria-pressed", active ? "true" : "false");
    const micLabel = active ? "Spegni il microfono" : "Attiva il microfono";
    micBtn.title = micLabel;
    micBtn.setAttribute("aria-label", micLabel);
    hudZone.classList.toggle("mic-on", active);
    micState.classList.toggle("on", active);
    micState.textContent = active
      ? (state === "listening" ? "IN ASCOLTO" : state === "error" ? "MIC ATTIVO · ERRORE" : "MIC ATTIVO")
      : "MIC SPENTO";
    if (data.last_heard && data.last_wake_at && data.last_wake_at !== lastWake) {
      lastWake = data.last_wake_at;
      add(data.last_heard, "me");
      add(data.last_reply, "nexus", "voce");
    }
  } catch (_) {
    voiceLabel.textContent = "voce: offline";
    voiceLabel.dataset.state = "error";
    voiceLevel.style.width = "0%";
    micBtn.classList.remove("on");
    hudZone.classList.remove("mic-on");
    micState.classList.remove("on");
    micState.textContent = "MIC SPENTO";
    if (voiceInfo) voiceInfo.textContent = "server non raggiungibile";
  }
}

micBtn.addEventListener("click", async () => {
  micBtn.disabled = true;
  try {
    const res = await fetch("/api/voice/toggle", { method: "POST" });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(typeof data.detail === "string" ? data.detail : "HTTP " + res.status);
    }
    await pollVoice();
    setTimeout(pollVoice, 700);
  } catch (err) {
    voiceError.hidden = false;
    voiceError.textContent = "Microfono: " + err.message;
  } finally {
    micBtn.disabled = false;
  }
});

const settingsBtn = document.getElementById("settingsBtn");
const settingsPanel = document.getElementById("settingsPanel");
const historyInfo = document.getElementById("historyInfo");
const cacheInfo = document.getElementById("cacheInfo");
const modelInfo = document.getElementById("modelInfo");
const remoteInfo = document.getElementById("remoteInfo");
const remoteHost = document.getElementById("remoteHost");
const remotePort = document.getElementById("remotePort");
const remoteToken = document.getElementById("remoteToken");
const remoteClearWrap = document.getElementById("remoteClearWrap");
const remoteClearToken = document.getElementById("remoteClearToken");
const remoteSaveInfo = document.getElementById("remoteSaveInfo");
const saveRemote = document.getElementById("saveRemote");
const updateBtn = document.getElementById("updateBtn");
const updateInfo = document.getElementById("updateInfo");
const updateResult = document.getElementById("updateResult");
const updateLog = document.getElementById("updateLog");
const voiceError = document.getElementById("voiceError");
const voiceLevel = document.getElementById("voiceLevel");
const voiceInfo = document.getElementById("voiceInfo");
let updatePollTimer = null;
let updateService = false;

function formatBytes(bytes) {
  if (bytes < 1024) return bytes + " B";
  if (bytes < 1024 * 1024) return Math.round(bytes / 1024) + " KB";
  return (bytes / (1024 * 1024)).toFixed(1).replace(".", ",") + " MB";
}

async function loadSettings() {
  try {
    const res = await fetch("/api/settings");
    const data = await res.json();
    historyInfo.textContent = data.history
      ? data.history + " messaggi in memoria"
      : "vuota";
    cacheInfo.textContent = data.cache.files
      ? data.cache.files + " file · " + formatBytes(data.cache.bytes)
      : "vuota";
    modelInfo.textContent =
      data.model + (data.media_enabled ? " · media attivi" : " · media spenti");
    const remote = data.remote || {};
    remoteHost.value = remote.host || "";
    remotePort.value = remote.port || 8765;
    remoteToken.value = "";
    remoteClearToken.checked = false;
    remoteClearWrap.hidden = !remote.token_set;
    remoteToken.placeholder = remote.token_set
      ? "token impostato: lascia vuoto per non cambiarlo"
      : "vuoto = nessun token";
    remoteInfo.textContent =
      remote.mode === "direct"
        ? "diretto: " + remote.host + ":" + remote.port + " (" + (remote.name || "pc2") + ")"
        : "in coda: pagina /remote o client (nessun IP impostato)";
  } catch (_) {
    historyInfo.textContent = "non disponibile";
    cacheInfo.textContent = "non disponibile";
    modelInfo.textContent = "non disponibile";
    remoteInfo.textContent = "non disponibile";
  }
}

function resetLog() {
  if (playerEl) {
    playerEl.pause();
    playerEl.remove();
    playerEl = null;
    playerSrc = "";
  }
  log.replaceChildren();
  hint = document.createElement("div");
  hint.className = "hint";
  hint.id = "hint";
  hint.textContent = "Cronologia cancellata. Scrivimi cosa vuoi fare.";
  log.appendChild(hint);
}

settingsBtn.addEventListener("click", () => {
  loadSettings();
  loadUpdateStatus();
  settingsPanel.showModal();
});

document.getElementById("clearHistory").addEventListener("click", async () => {
  if (!confirm("Cancellare la cronologia della chat? Non si può annullare.")) return;
  try {
    await fetch("/api/reset", { method: "POST" });
    resetLog();
    await loadSettings();
  } catch (err) {
    window.alert("Non riesco a cancellare la cronologia: " + err.message);
  }
});

document.getElementById("clearCache").addEventListener("click", async () => {
  if (!confirm("Svuotare la cache audio? I brani andranno scaricati di nuovo.")) return;
  try {
    const res = await fetch("/api/media/clear", { method: "POST" });
    if (!res.ok) throw new Error("HTTP " + res.status);
    if (playerEl) {
      playerEl.pause();
      playerEl.remove();
      playerEl = null;
      playerSrc = "";
    }
    await loadSettings();
  } catch (err) {
    window.alert("Non riesco a svuotare la cache: " + err.message);
  }
});

saveRemote.addEventListener("click", async () => {
  remoteSaveInfo.textContent = "Salvo…";
  try {
    const res = await fetch("/api/remote/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        host: remoteHost.value.trim(),
        port: Number(remotePort.value || 8765),
        token: remoteToken.value,
        clear_token: remoteClearToken.checked,
      }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(typeof data.detail === "string" ? data.detail : "HTTP " + res.status);
    }
    remoteSaveInfo.textContent = "Salvato.";
    await loadSettings();
  } catch (err) {
    remoteSaveInfo.textContent = err.message;
  }
});

function showUpdate(data) {
  if (typeof data.service !== "undefined") updateService = Boolean(data.service);
  if (data.running) {
    updateInfo.textContent = "in corso…";
    updateResult.textContent = "Aggiornamento in corso, non chiudere il server.";
    updateBtn.disabled = true;
  } else if (data.done) {
    updateInfo.textContent = data.ok
      ? "ultimo: riuscito"
      : "ultimo: non riuscito (codice " + data.returncode + ")";
    updateBtn.disabled = false;
  } else {
    updateInfo.textContent = "nessun aggiornamento eseguito";
    updateBtn.disabled = false;
  }
  updateLog.textContent = data.log || "";
  updateLog.hidden = !data.log;
}

async function pollUpdate(wasRunning) {
  try {
    const res = await fetch("/api/update/status");
    if (!res.ok) throw new Error("HTTP " + res.status);
    const data = await res.json();
    showUpdate(data);
    if (data.running) {
      updatePollTimer = setTimeout(() => pollUpdate(true), 2000);
      return;
    }
    if (data.done) {
      if (data.ok) {
        if (updateService) {
          updateResult.textContent = "Aggiornamento completato: ricarico la pagina…";
          setTimeout(() => location.reload(), 1500);
        } else {
          updateResult.textContent =
            "Aggiornamento completato. Riavvia nexus dal terminale per usare la nuova versione.";
        }
      } else {
        updateResult.textContent = "Aggiornamento non riuscito: guarda il messaggio sotto.";
        updateLog.hidden = false;
      }
    }
  } catch (err) {
    if (wasRunning) {
      updateResult.textContent = "Il server si sta riavviando…";
      updatePollTimer = setTimeout(() => pollUpdate(true), 2500);
    } else {
      updateResult.textContent = "Stato non disponibile: " + err.message;
    }
  }
}

async function loadUpdateStatus() {
  try {
    const res = await fetch("/api/update/status");
    if (!res.ok) return;
    const data = await res.json();
    showUpdate(data);
    if (data.running) pollUpdate(true);
  } catch (_) {}
}

updateBtn.addEventListener("click", async () => {
  if (!confirm("Aggiornare N.E.X.U.S? Config, dati e modelli restano.")) return;
  updateBtn.disabled = true;
  updateResult.textContent = "Avvio…";
  try {
    const res = await fetch("/api/update", { method: "POST" });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(typeof data.detail === "string" ? data.detail : "HTTP " + res.status);
    }
    updateService = Boolean(data.service);
    updateResult.textContent = "Aggiornamento avviato…";
    if (updatePollTimer) clearTimeout(updatePollTimer);
    updatePollTimer = setTimeout(() => pollUpdate(true), 1500);
  } catch (err) {
    updateBtn.disabled = false;
    updateResult.textContent = err.message;
  }
});

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const message = input.value.trim();
  if (!message) return;
  input.value = "";
  ask(message);
});

document.getElementById("chips").addEventListener("click", (event) => {
  if (event.target.tagName === "BUTTON") ask(event.target.textContent);
});

const cameraBtn = document.getElementById("cameraBtn");
const cameraPanel = document.getElementById("cameraPanel");
const cameraView = document.getElementById("cameraView");
const cameraInfo = document.getElementById("cameraInfo");
const cameraInstall = document.getElementById("cameraInstall");
const cameraShot = document.getElementById("cameraShot");
const cameraRecord = document.getElementById("cameraRecord");
const recordInfo = document.getElementById("recordInfo");
const recordingsInfo = document.getElementById("recordingsInfo");
const recordingsList = document.getElementById("recordingsList");
const recordingPlayer = document.getElementById("recordingPlayer");

let recording = false;
let recordStartedAt = 0;
let recordTimer = null;

function formatClock(seconds) {
  const total = Math.max(0, Math.floor(seconds));
  const minutes = String(Math.floor(total / 60)).padStart(2, "0");
  return minutes + ":" + String(total % 60).padStart(2, "0");
}

function recordingLabel(name) {
  const parts = name.match(/^registrazione-(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})/);
  if (!parts) return name;
  return parts[3] + "/" + parts[2] + "/" + parts[1] + " " + parts[4] + ":" + parts[5];
}

function stopCamera() {
  cameraView.removeAttribute("src");
  cameraView.hidden = true;
  recordingPlayer.pause();
  recordingPlayer.removeAttribute("src");
  recordingPlayer.hidden = true;
}

function startCamera() {
  cameraView.hidden = false;
  cameraView.src = "/api/camera/stream?t=" + Date.now();
}

function setRecordingUI(on, seconds) {
  recording = on;
  cameraBtn.textContent = on ? "🔴" : "📷";
  cameraBtn.title = on ? "Registrazione in corso" : "Fotocamera";
  cameraRecord.textContent = on ? "Ferma" : "Registra";
  recordInfo.hidden = !on;
  if (on) {
    recordStartedAt = Date.now() - Math.max(0, seconds || 0) * 1000;
    tickRecord();
    if (recordTimer) clearInterval(recordTimer);
    recordTimer = setInterval(tickRecord, 1000);
  } else if (recordTimer) {
    clearInterval(recordTimer);
    recordTimer = null;
  }
}

function tickRecord() {
  if (!recording) return;
  recordInfo.textContent =
    "● Registrazione in corso · " + formatClock((Date.now() - recordStartedAt) / 1000);
}

async function waitStreamingOff() {
  for (let i = 0; i < 25; i++) {
    try {
      const res = await fetch("/api/camera/status");
      const data = await res.json();
      if (!data.streaming) return;
    } catch (_) {}
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
}

async function openCamera() {
  cameraInfo.textContent = "Controllo la fotocamera…";
  cameraShot.disabled = true;
  cameraRecord.disabled = true;
  cameraInstall.hidden = true;
  cameraInstall.disabled = false;
  cameraPanel.showModal();
  try {
    const res = await fetch("/api/camera/status");
    if (!res.ok) throw new Error("HTTP " + res.status);
    const data = await res.json();
    await refreshRecordings();
    if (!data.available) {
      cameraInfo.textContent = data.error || "Fotocamera non disponibile.";
      cameraInstall.hidden = false;
      cameraInstall.textContent = (data.error || "").includes("ffmpeg")
        ? "Installa ffmpeg"
        : "Installa / ripara";
      return;
    }
    cameraInstall.hidden = true;
    cameraRecord.disabled = false;
    if (data.recording) {
      cameraInfo.textContent = "Registrazione in corso: la diretta è ferma.";
      setRecordingUI(true, data.recording_seconds);
      return;
    }
    cameraInfo.textContent =
      data.device + " · " + data.width + "×" + data.height + " · " + data.fps + " fps";
    cameraShot.disabled = false;
    startCamera();
  } catch (err) {
    cameraInfo.textContent = "Non riesco a controllare la fotocamera: " + err.message;
  }
}

cameraInstall.addEventListener("click", async () => {
  cameraInstall.disabled = true;
  cameraInfo.textContent = "Controllo e installo quello che manca…";
  try {
    const res = await fetch("/api/camera/install", { method: "POST" });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(typeof data.detail === "string" ? data.detail : "HTTP " + res.status);
    }
    cameraInfo.textContent =
      data.message || (data.ok ? "Fotocamera pronta." : "Fotocamera non disponibile.");
    const st = data.status || {};
    if (st.available) {
      cameraInstall.hidden = true;
      cameraRecord.disabled = false;
      cameraShot.disabled = false;
      if (!recording) startCamera();
    } else if (st.recording) {
      cameraRecord.disabled = false;
    }
  } catch (err) {
    cameraInfo.textContent = "Installazione non riuscita: " + err.message;
  } finally {
    cameraInstall.disabled = false;
  }
});

cameraView.addEventListener("error", () => {
  if (!recording) {
    cameraInfo.textContent =
      "Diretta non disponibile: fotocamera occupata o già aperta in un'altra scheda.";
  }
});

cameraBtn.addEventListener("click", openCamera);
cameraPanel.addEventListener("close", stopCamera);

cameraShot.addEventListener("click", async () => {
  cameraShot.disabled = true;
  try {
    const res = await fetch("/api/camera/snapshot", { cache: "no-store" });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.detail || "HTTP " + res.status);
    }
    const url = URL.createObjectURL(await res.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download =
      "nexus-foto-" + new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-") + ".jpg";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
    cameraInfo.textContent = "Foto salvata nei download del browser.";
  } catch (err) {
    cameraInfo.textContent = "Non riesco a scattare la foto: " + err.message;
  } finally {
    cameraShot.disabled = false;
  }
});

async function startRecording() {
  cameraRecord.disabled = true;
  cameraInfo.textContent = "Preparo la registrazione…";
  stopCamera();
  await waitStreamingOff();
  try {
    const res = await fetch("/api/camera/record/start", { method: "POST" });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.detail || "HTTP " + res.status);
    }
    const data = await res.json();
    setRecordingUI(true, 0);
    cameraShot.disabled = true;
    cameraInfo.textContent =
      "Registro sul server: la diretta è ferma. Massimo " + formatClock(data.max_seconds) + ".";
  } catch (err) {
    cameraInfo.textContent = "Non riesco a registrare: " + err.message;
    startCamera();
  } finally {
    cameraRecord.disabled = false;
  }
}

async function stopRecording() {
  cameraRecord.disabled = true;
  try {
    const res = await fetch("/api/camera/record/stop", { method: "POST" });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.detail || "HTTP " + res.status);
    }
    const data = await res.json();
    setRecordingUI(false);
    cameraShot.disabled = false;
    cameraInfo.textContent = "Registrazione salvata: " + data.name + ".";
    await refreshRecordings();
    if (cameraPanel.open) startCamera();
  } catch (err) {
    cameraInfo.textContent = "Non riesco a fermare la registrazione: " + err.message;
  } finally {
    cameraRecord.disabled = false;
  }
}

cameraRecord.addEventListener("click", () => {
  if (recording) stopRecording();
  else startRecording();
});

async function refreshRecordings() {
  try {
    const res = await fetch("/api/camera/recordings");
    if (!res.ok) throw new Error("HTTP " + res.status);
    const data = await res.json();
    recordingsList.replaceChildren();
    const items = data.recordings || [];
    if (!items.length) {
      recordingsInfo.textContent = "nessuna";
      return;
    }
    const total = items.reduce((sum, item) => sum + item.bytes, 0);
    recordingsInfo.textContent = items.length + " · " + formatBytes(total);
    for (const item of items) {
      const row = document.createElement("li");
      const play = document.createElement("button");
      play.type = "button";
      play.className = "name";
      play.textContent = recordingLabel(item.name);
      play.title = "Riproduci " + item.name;
      play.addEventListener("click", () => {
        recordingPlayer.src = item.url;
        recordingPlayer.hidden = false;
        recordingPlayer.play().catch(() => {});
      });
      const size = document.createElement("span");
      size.className = "size";
      size.textContent = formatBytes(item.bytes);
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "danger remove";
      remove.textContent = "×";
      remove.title = "Elimina " + item.name;
      remove.addEventListener("click", async () => {
        if (!confirm("Eliminare " + item.name + "? Non si può annullare.")) return;
        try {
          const del = await fetch(
            "/api/camera/recordings/" + encodeURIComponent(item.name),
            { method: "DELETE" }
          );
          if (!del.ok) {
            const info = await del.json().catch(() => ({}));
            throw new Error(info.detail || "HTTP " + del.status);
          }
          if (recordingPlayer.src.endsWith(item.url)) {
            recordingPlayer.removeAttribute("src");
            recordingPlayer.hidden = true;
          }
          await refreshRecordings();
        } catch (err) {
          window.alert("Non riesco a eliminare: " + err.message);
        }
      });
      row.append(play, size, remove);
      recordingsList.appendChild(row);
    }
  } catch (err) {
    recordingsInfo.textContent = "non disponibili";
  }
}

setInterval(async () => {
  if (!recording) return;
  try {
    const res = await fetch("/api/camera/status");
    const data = await res.json();
    if (!data.recording) {
      setRecordingUI(false);
      cameraShot.disabled = false;
      cameraInfo.textContent = "Registrazione terminata.";
      await refreshRecordings();
      if (cameraPanel.open) startCamera();
    }
  } catch (_) {}
}, 2000);

input.focus();
pollVoice();
setInterval(pollVoice, 3000);
setInterval(syncPlayer, 2000);
