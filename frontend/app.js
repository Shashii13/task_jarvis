const connectBtn = document.getElementById("connectBtn");
const talkBtn = document.getElementById("talkBtn");
const resetBtn = document.getElementById("resetBtn");
const userTextEl = document.getElementById("userText");
const assistantTextEl = document.getElementById("assistantText");
const latencyEl = document.getElementById("latency");
const statusEl = document.getElementById("status");

let ws = null;
let stream = null;
let mediaRecorder = null;
let audioCtx = null;
let analyser = null;
let monitorRAF = null;
let chunks = [];

function setStatus(text) {
  statusEl.textContent = text;
}

function arrayBufferToBase64(buf) {
  const bytes = new Uint8Array(buf);
  let binary = "";
  for (let i = 0; i < bytes.byteLength; i += 1) binary += String.fromCharCode(bytes[i]);
  return btoa(binary);
}

async function blobToPCM16(blob) {
  const arr = await blob.arrayBuffer();
  const tmpCtx = new AudioContext({ sampleRate: 16000 });
  const decoded = await tmpCtx.decodeAudioData(arr.slice(0));
  const channel = decoded.getChannelData(0);

  const pcm = new Int16Array(channel.length);
  for (let i = 0; i < channel.length; i += 1) {
    const s = Math.max(-1, Math.min(1, channel[i]));
    pcm[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
  }
  await tmpCtx.close();
  return pcm.buffer;
}

function playWavFromB64(wavB64) {
  const binary = atob(wavB64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
  const blob = new Blob([bytes], { type: "audio/wav" });
  const url = URL.createObjectURL(blob);
  const audio = new Audio(url);
  audio.play().finally(() => {
    setTimeout(() => URL.revokeObjectURL(url), 5000);
  });
}

function startLevelMonitor() {
  const data = new Uint8Array(analyser.frequencyBinCount);
  const tick = () => {
    analyser.getByteTimeDomainData(data);
    let peak = 0;
    for (let i = 0; i < data.length; i += 1) {
      const v = Math.abs(data[i] - 128) / 128;
      if (v > peak) peak = v;
    }
    if (mediaRecorder?.state === "recording") {
      setStatus(`Listening... level=${peak.toFixed(2)}`);
    }
    monitorRAF = requestAnimationFrame(tick);
  };
  tick();
}

async function connect() {
  if (ws) return;
  ws = new WebSocket(`ws://${location.hostname}:8000/ws/conversation`);

  ws.onopen = async () => {
    setStatus("Connected");
    talkBtn.disabled = false;
    resetBtn.disabled = false;
    ws.send(JSON.stringify({ type: "start" }));

    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    audioCtx = new AudioContext();
    const source = audioCtx.createMediaStreamSource(stream);
    analyser = audioCtx.createAnalyser();
    analyser.fftSize = 512;
    source.connect(analyser);
    startLevelMonitor();
  };

  ws.onmessage = (evt) => {
    const msg = JSON.parse(evt.data);
    if (msg.type === "transcript") userTextEl.textContent = msg.text || "(no speech detected)";
    if (msg.type === "assistant_text") assistantTextEl.textContent = msg.text || "";
    if (msg.type === "latency") {
      latencyEl.textContent = `ASR=${msg.asr_ms}  LLM=${msg.llm_ms}  TTS=${msg.tts_ms}  TOTAL=${msg.total_ms}`;
    }
    if (msg.type === "assistant_audio") playWavFromB64(msg.wav_b64);
    if (msg.type === "error") setStatus(`Error: ${msg.message}`);
  };

  ws.onclose = () => {
    setStatus("Disconnected");
    talkBtn.disabled = true;
    resetBtn.disabled = true;
    ws = null;
  };
}

function startRecording() {
  if (!ws || !stream) return;
  chunks = [];
  mediaRecorder = new MediaRecorder(stream, { mimeType: "audio/webm;codecs=opus" });
  mediaRecorder.ondataavailable = (e) => {
    if (e.data && e.data.size > 0) chunks.push(e.data);
  };
  mediaRecorder.start(250);
  setStatus("Listening... hold button and speak");
}

async function stopRecordingAndSend() {
  if (!mediaRecorder) return;
  const done = new Promise((resolve) => {
    mediaRecorder.onstop = resolve;
  });
  mediaRecorder.stop();
  await done;

  setStatus("Processing turn...");
  for (const chunk of chunks) {
    const pcmBuf = await blobToPCM16(chunk);
    ws.send(
      JSON.stringify({
        type: "audio",
        pcm_b64: arrayBufferToBase64(pcmBuf),
      }),
    );
  }
  ws.send(JSON.stringify({ type: "end_turn" }));
}

connectBtn.addEventListener("click", connect);

talkBtn.addEventListener("mousedown", startRecording);
talkBtn.addEventListener("touchstart", (e) => {
  e.preventDefault();
  startRecording();
});

["mouseup", "mouseleave", "touchend"].forEach((eventName) => {
  talkBtn.addEventListener(eventName, (e) => {
    e.preventDefault();
    stopRecordingAndSend();
  });
});

resetBtn.addEventListener("click", () => {
  if (!ws) return;
  userTextEl.textContent = "";
  assistantTextEl.textContent = "";
  latencyEl.textContent = "-";
  ws.send(JSON.stringify({ type: "reset" }));
  setStatus("Conversation reset");
});
