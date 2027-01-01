// Renders what the server sends, streams the mic while listening, plays replies.
// The server owns the state. The page only picks a screen itself when it cannot
// hear from the server: if the connection or the mic is lost it goes back to Idle.

const MIC_NEEDED = "Microphone access is needed to order.";
const CONNECTION_LOST = "Connection lost. Please start again.";
const LABELS = {
  idle: "",
  listening: "Listening",
  thinking: "Thinking",
  speaking: "Speaking",
  done: "Order complete",
};

const $ = (id) => document.getElementById(id);
const bars = [...$("bars").children];
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");

let state = "idle";
let socket = null; // set only while connected and ready
let audio = null; // AudioContext and mic of the order in progress

// Connection

let connecting = null; // shared, so a click while the page connects opens no second socket

function connect() {
  connecting ??= openSocket().finally(() => (connecting = null));
  return connecting;
}

function openSocket() {
  return new Promise((resolve, reject) => {
    let ready = false;
    const scheme = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${scheme}://${location.host}/ws`);
    ws.binaryType = "arraybuffer";
    ws.onmessage = ({ data }) => {
      if (!ready) {
        // The first message is the server's Idle, which the page already shows.
        ready = true;
        socket = ws;
        resolve();
      } else if (socket !== ws) {
        return; // given up on by stop()
      } else if (data instanceof ArrayBuffer) {
        play(data);
      } else {
        handle(JSON.parse(data));
      }
    };
    ws.onclose = () => {
      reject(new Error("connection closed"));
      if (socket !== ws) return;
      socket = null;
      // A confirmed order needs no message: starting again would place it twice.
      if (state === "done") stop("");
      else if (state !== "idle" || audio) stop(CONNECTION_LOST);
    };
  });
}

function send(message) {
  socket?.send(JSON.stringify(message));
}

function handle(message) {
  switch (message.type) {
    case "state":
      showState(message.state);
      break;
    case "transcript":
      $("transcript").textContent = message.text;
      $("customer").hidden = !message.text;
      $("reply").textContent = "";
      break;
    case "reply":
      $("reply").textContent = message.text;
      break;
    case "order":
      showOrder(message);
      break;
    case "error":
      $("message").textContent = message.message;
      break;
  }
}

// Starting and stopping

async function start() {
  const button = $("start");
  button.disabled = true;
  $("message").textContent = "";
  // Created before any waiting, while the click still allows the page to play sound.
  const context = new AudioContext();
  const current = { context, mic: null, micLevel: null, playLevel: null };
  audio = current;
  try {
    if (!socket) await connect();
  } catch {
    return stop(CONNECTION_LOST);
  }
  try {
    await openMic(current);
  } catch (error) {
    console.error(error);
    if (audio === current) return stop(MIC_NEEDED);
  }
  if (audio !== current) {
    // The connection dropped while the browser was asking about the mic.
    current.mic?.getTracks().forEach((track) => track.stop());
    return;
  }
  $("customer").hidden = true;
  $("reply").textContent = "";
  send({ type: "start" });
}

async function openMic(current) {
  const { context } = current;
  current.mic = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });
  if (audio !== current) return;
  await context.audioWorklet.addModule("mic-worklet.js");
  await context.resume();
  const source = context.createMediaStreamSource(current.mic);
  const worklet = new AudioWorkletNode(context, "mic", {
    numberOfOutputs: 0,
    channelCount: 1,
    channelCountMode: "explicit",
  });
  worklet.port.onmessage = ({ data }) => {
    if (state === "listening") socket?.send(data);
  };
  current.micLevel = context.createAnalyser();
  current.playLevel = context.createAnalyser();
  current.playLevel.connect(context.destination);
  source.connect(worklet);
  source.connect(current.micLevel);
  current.mic.getAudioTracks()[0].onended = () => {
    if (audio === current) stop(MIC_NEEDED);
  };
}

// Back to Idle without hearing it from the server.
function stop(message) {
  const ws = socket;
  socket = null;
  ws?.close(); // the server drops the order; the next click connects again
  $("message").textContent = message;
  showState("idle");
}

function closeAudio() {
  audio?.mic?.getTracks().forEach((track) => track.stop());
  audio?.context.close();
  audio = null;
}

// Screen

function showState(next) {
  state = next;
  document.body.dataset.state = next;
  $("state-label").textContent = LABELS[next];
  $("order-title").textContent = next === "done" ? "Order confirmed" : "Your order";
  if (next === "idle" || next === "done") closeAudio();
  if (next === "idle") $("start").disabled = false;
  if (next === "listening" || next === "speaking") requestAnimationFrame(() => animate(next));
}

let shownLines = [];

function showOrder({ lines, total }) {
  const list = $("order-lines");
  const keys = lines.map((line) => JSON.stringify(line));
  const changed = keys.findLastIndex((key, i) => key !== shownLines[i]);
  shownLines = keys;
  const scrolled = list.scrollTop;
  list.replaceChildren(...lines.map(orderLine));
  $("order-empty").hidden = lines.length > 0;
  $("order-total").hidden = lines.length === 0;
  $("total-amount").textContent = total;
  // Nobody is at the mouse, so bring the changed line into view. Only the list
  // scrolls, never the page, which would hide the indicator.
  list.scrollTop = changed < 0 ? scrolled : list.children[changed].offsetTop;
}

function orderLine(line) {
  const item = document.createElement("li");
  const text = document.createElement("div");
  text.append(element("line-name", `${line.quantity} × ${line.name}`));
  for (const detail of [line.size, ...line.modifiers]) {
    if (detail) text.append(element("line-details", detail));
  }
  item.append(text, element("line-total", line.total));
  return item;
}

function element(className, text) {
  const div = document.createElement("div");
  div.className = className;
  div.textContent = text;
  return div;
}

// Sound

async function play(wav) {
  const current = audio;
  if (!current) return;
  try {
    const source = current.context.createBufferSource();
    source.buffer = await current.context.decodeAudioData(wav);
    source.connect(current.playLevel);
    source.onended = () => {
      // The speaker runs behind the audio clock, noticeably so over Bluetooth.
      const { outputLatency, baseLatency } = current.context;
      setTimeout(() => {
        if (audio === current) send({ type: "playback_done" });
      }, 1000 * (outputLatency || baseLatency || 0));
    };
    source.start();
  } catch (error) {
    console.error(error);
    // The caption still shows the reply, so let the order go on.
    if (audio === current) send({ type: "playback_done" });
  }
}

// Motion. These are sound levels for the indicator, never a source of state.

let animation = 0;

function animate(shown) {
  const run = ++animation;
  const samples = new Float32Array(2048);
  const disc = $("mic-disc");
  let level = 0;
  let last = performance.now();

  function frame(now) {
    if (run !== animation || state !== shown || !audio || reducedMotion.matches) {
      disc.style.transform = "";
      bars.forEach((bar) => (bar.style.height = ""));
      return;
    }
    if (shown === "listening") {
      audio.micLevel.getFloatTimeDomainData(samples);
      const smoothing = 1 - Math.exp(-(now - last) / 100);
      level += (loudness(samples) - level) * smoothing;
      disc.style.transform = `scale(${1 + 0.15 * level})`;
    } else {
      audio.playLevel.getFloatTimeDomainData(samples);
      const part = Math.floor(samples.length / bars.length);
      bars.forEach((bar, i) => {
        const heard = loudness(samples.subarray(i * part, (i + 1) * part));
        bar.style.height = `${16 + 48 * heard}px`;
      });
    }
    last = now;
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
}

// 0 for silence, 1 for loud speech.
function loudness(samples) {
  let sum = 0;
  for (const sample of samples) sum += sample * sample;
  return Math.min(1, 5 * Math.sqrt(sum / samples.length));
}

$("start").addEventListener("click", start);
connect().catch(() => {}); // the next click tries again
