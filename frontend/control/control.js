
const statusLabel = document.getElementById("status");
const modeButtons = document.querySelectorAll("button[mode]");
const viewToggle = document.getElementById("view-toggle");

// Remember the latest FLL view so the toggle knows what to switch to.
let currentFllView = "fll-sheet";

function render(state) {
  console.log("rendering state: %o", state);

  modeButtons.forEach((b) => {
    b.classList.toggle("active", b.getAttribute("mode") === state.mode);
  });

  document.getElementById("fll-comp-controls").hidden =
    state.mode !== "fll-comp";

  // The button names the view you would switch TO.
  currentFllView = state.fll_view;
  viewToggle.textContent =
    currentFllView === "fll-sheet" ? "Show Timer" : "Show Spreadsheet";

  // Keep the audio controls in sync (e.g. another tablet changed them).
  if (state.audio) {
    renderAudio(state.audio);
  }
}

// POST helper
async function post(url, body) {
  console.log("POST", url, body);

  try {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });

    if (!res.ok) {
      // FastAPI puts the reason in {"detail": ...}
      let detail = "";
      try {
        detail = (await res.json()).detail;
      } catch (_) {}
      if (typeof detail !== "string") detail = JSON.stringify(detail);
      console.error(url, "rejected:", res.status, detail);

      // Tell the person on the tablet, and put every control back to what the
      // server really has, since the change didn't happen.
      showToast(detail || `Request failed (${res.status})`);
      refreshState();
    }
  } catch (err) {
    console.error("Could not reach server:", err);
    showToast("Could not reach the server");
  }
}

let toastTimer;
function showToast(message) {
  let el = document.getElementById("toast");
  if (!el) {
    el = document.createElement("div");
    el.id = "toast";
    document.body.appendChild(el);
  }
  el.textContent = message;
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 4000);
}

async function refreshState() {
  try {
    const res = await fetch("/api/status");
    if (res.ok) render(await res.json());
  } catch (_) {}
}

// Timer controls
document.getElementById("timer-start").addEventListener("click", () => {
  post("/api/timer/start");
});

document.getElementById("timer-stop").addEventListener("click", () => {
  post("/api/timer/stop");
});


const THUMB_H = 36; // must match --thumb-h in control.css

function createRangeSlider(root, { min = 0, max = 100, low, high, onCommit }) {
  const label = root.dataset.label || "Volume";
  root.innerHTML = `
    <div class="range-track"></div>
    <div class="range-fill"></div>
    <div class="range-thumb range-high" role="slider" tabindex="0"
         aria-label="${label} high" aria-orientation="vertical">
      <span class="range-label"><small>High</small><span class="val"></span></span>
    </div>
    <div class="range-thumb range-low" role="slider" tabindex="0"
         aria-label="${label} low" aria-orientation="vertical">
      <span class="range-label"><small>Low</small><span class="val"></span></span>
    </div>`;

  const thumbs = {
    high: root.querySelector(".range-high"),
    low: root.querySelector(".range-low"),
  };

  let lo = low;
  let hi = high;
  let active = null;       // "low", "high", "pending" (decide on first move), or null
  let offset = 0;          // where inside the handle you grabbed it, in value units
  let lastCommitted = `${lo}-${hi}`;
  let keyTimer = null;

  const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  const frac = (v) => (v - min) / (max - min);

  function draw() {
    root.style.setProperty("--low", frac(lo));
    root.style.setProperty("--high", frac(hi));
    thumbs.low.querySelector(".val").textContent = lo;
    thumbs.high.querySelector(".val").textContent = hi;

    thumbs.low.setAttribute("aria-valuemin", min);
    thumbs.low.setAttribute("aria-valuemax", hi); // Low can't pass High
    thumbs.low.setAttribute("aria-valuenow", lo);
    thumbs.high.setAttribute("aria-valuemin", lo); // High can't go under Low
    thumbs.high.setAttribute("aria-valuemax", max);
    thumbs.high.setAttribute("aria-valuenow", hi);
  }

  function setValue(which, v) {
    if (which === "low") lo = clamp(Math.round(v), min, hi);
    else hi = clamp(Math.round(v), lo, max);
    draw();
  }

  // Convert a pointer position to a value (top of the track = max).
  function valueAt(event) {
    const rect = root.getBoundingClientRect();
    const usable = rect.height - THUMB_H;
    const f = 1 - (event.clientY - rect.top - THUMB_H / 2) / usable;
    return min + clamp(f, 0, 1) * (max - min);
  }

  function commit() {
    const now = `${lo}-${hi}`;
    if (now === lastCommitted) return;
    lastCommitted = now;
    onCommit?.(lo, hi);
  }

  root.addEventListener("pointerdown", (event) => {
    event.preventDefault();
    const v = valueAt(event);
    const grabbed = event.target.closest(".range-thumb");

    if (grabbed) {
      // Grabbing a handle: no jump, keep the spot you pressed on it.
      if (lo === hi) {
        active = "pending"; // both handles are stacked, so wait for the drag direction
        offset = 0;
      } else {
        active = grabbed === thumbs.low ? "low" : "high";
        offset = v - (active === "low" ? lo : hi);
      }
    } else {
      // Pressed on the bare track: the nearest handle jumps there.
      if (lo === hi) active = v >= hi ? "high" : "low";
      else active = Math.abs(v - lo) <= Math.abs(v - hi) ? "low" : "high";
      offset = 0;
      setValue(active, v);
    }

    if (active !== "pending") thumbs[active].classList.add("dragging");
    root.setPointerCapture(event.pointerId);
  });

  root.addEventListener("pointermove", (event) => {
    if (!active) return;
    const v = valueAt(event);

    if (active === "pending") {
      if (Math.round(v) === hi) return; // not moved yet
      active = v > hi ? "high" : "low";
      thumbs[active].classList.add("dragging");
    }
    setValue(active, v - offset);
  });

  function release() {
    if (!active) return;
    if (active !== "pending") thumbs[active].classList.remove("dragging");
    active = null;
    commit();
  }
  root.addEventListener("pointerup", release);
  root.addEventListener("pointercancel", release);

  // Keyboard support (also helps with a mouse-less setup).
  root.addEventListener("keydown", (event) => {
    const which = event.target.closest(".range-thumb") === thumbs.low ? "low" : "high";
    const current = which === "low" ? lo : hi;
    const steps = {
      ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1,
      PageUp: 10, PageDown: -10,
    };

    let next;
    if (event.key in steps) next = current + steps[event.key];
    else if (event.key === "Home") next = min;
    else if (event.key === "End") next = max;
    else return;

    event.preventDefault();
    setValue(which, next);
    clearTimeout(keyTimer);
    keyTimer = setTimeout(commit, 250); // wait until the key presses pause
  });

  draw();

  return {
    // Update from the server. Ignored while you're mid-drag so it can't fight your finger.
    set(newLow, newHigh) {
      if (active) return;
      lo = newLow;
      hi = newHigh;
      lastCommitted = `${lo}-${hi}`;
      draw();
    },

    // Glow the handle whose level is in effect right now ("low", "high" or null).
    setInEffect(which) {
      thumbs.low.classList.toggle("in-effect", which === "low");
      thumbs.high.classList.toggle("in-effect", which === "high");
    },
  };
}

const rangeSliders = {}; // "music" -> slider

document.querySelectorAll(".range-slider").forEach((root) => {
  const setting = root.dataset.setting;

  // 20 / 80 are the same defaults the server starts with.
  rangeSliders[setting] = createRangeSlider(root, {
    low: 20,
    high: 80,
    onCommit: (low, high) => post("/api/audio/music-range", { low, high }), //sends the new ducking range to backend
  });
});

// ---- Audio controls: duck button, mic slider, mute button -------------

const duckButton = document.getElementById("duck-toggle");
const micSlider = document.getElementById("mic-volume");
const micReadout = document.getElementById("mic-readout");
const micMuteButton = document.getElementById("mic-mute");

let currentDucked = false;
let currentMuted = false;
let micDragging = false; // don't let a server update yank the slider from under your finger

function renderAudio({ music, mic }) {
  rangeSliders.music?.set(music.low, music.high);
  rangeSliders.music?.setInEffect(music.ducked ? "low" : "high");

  currentDucked = music.ducked;
  duckButton.classList.toggle("active", music.ducked);
  duckButton.textContent = music.ducked ? "Music Ducked (tap to restore)" : "Duck Music";

  currentMuted = mic.muted;
  micMuteButton.classList.toggle("muted", mic.muted);
  micMuteButton.textContent = mic.muted ? "Mic Muted (tap to unmute)" : "Mute Mic";
  micSlider.classList.toggle("is-muted", mic.muted);

  if (!micDragging) {
    micSlider.value = mic.level;
    micReadout.textContent = mic.level;
  }
}

// The buttons wait for the server to confirm (it broadcasts the new state), so
// they only change once the mixer has really been told.
duckButton.addEventListener("click", () => {
  post("/api/audio/set-audio-duck", { ducked: !currentDucked });
});

micMuteButton.addEventListener("click", () => {
  post("/api/audio/mic-mute", { muted: !currentMuted });
});

micSlider.addEventListener("pointerdown", () => {
  micDragging = true;
});
window.addEventListener("pointerup", () => {
  micDragging = false;
});
window.addEventListener("pointercancel", () => {
  micDragging = false;
});

// "input" fires continuously while dragging (update the number only);
// "change" fires once on release (that's when we tell the server).
micSlider.addEventListener("input", () => {
  micReadout.textContent = micSlider.value;
});
micSlider.addEventListener("change", () => {
  post("/api/audio/mic-level", { level: parseInt(micSlider.value, 10) });
});

// FLL view toggle
viewToggle.addEventListener("click", () => {
  const next =
    currentFllView === "fll-sheet" ? "fll-timer" : "fll-sheet";

  post("/api/fll-view", { view: next });
});

// Mode controls
async function setMode(mode) {
  try {
    const res = await fetch("/api/mode", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode }),
    });

    if (!res.ok) {
      console.error("Server rejected mode:", res.status);
    }
  } catch (err) {
    console.error("Could not reach server:", err);
  }
}

modeButtons.forEach((button) => {
  button.addEventListener("click", () => {
    setMode(button.getAttribute("mode"));
  });
});

// WebSocket connection
function connect() {
  const ws = new WebSocket(`ws://${location.host}/ws`);

  ws.onopen = () => {
    statusLabel.textContent = "Connected";
    statusLabel.classList.add("ok");
  };

  ws.onmessage = (event) => {
    const msg = JSON.parse(event.data);

    if (msg.type === "state") {
      render(msg.data);
    }
  };

  ws.onclose = () => {
    statusLabel.textContent = "Reconnecting...";
    statusLabel.classList.remove("ok");

    setTimeout(connect, 1000);
  };
}

connect();
