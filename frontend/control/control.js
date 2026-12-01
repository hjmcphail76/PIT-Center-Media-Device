
const statusLabel = document.getElementById("status");
const modeButtons = document.querySelectorAll("button[mode]");
const viewToggle = document.getElementById("view-toggle");

// Remembered from the latest state message, so the toggle knows what to switch to.
let currentFllView = "fll-sheet";

function render(state) {
  console.log("rendering state: %o", state);
  modeButtons.forEach((b) => {
    b.classList.toggle("active", b.getAttribute("mode") === state.mode);
  });

  document.getElementById("fll-comp-controls").hidden = state.mode !== "fll-comp"; // Only show the FLL buttons in FLL mode.

  // The button names the view you would switch TO.
  currentFllView = state.fll_view;
  viewToggle.textContent =
    currentFllView === "fll-sheet" ? "Show Timer" : "Show Spreadsheet";
}

// Small helper for the new buttons: POST to the server, optionally with JSON.
async function post(url, body) {
  try {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    if (!res.ok) console.error(url, "rejected:", res.status);
  } catch (err) {
    console.error("Could not reach server:", err);
  }
}

document.getElementById("timer-start").addEventListener("click", () => {
  post("/api/timer/start");
});

document.getElementById("timer-stop").addEventListener("click", () => {
  post("/api/timer/stop");
});

viewToggle.addEventListener("click", () => {
  const next = currentFllView === "fll-sheet" ? "fll-timer" : "fll-sheet";
  post("/api/fll-view", { view: next });
});

async function setMode(mode) {
  try {

    const res = await fetch("/api/mode", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode }),
    });

    if (!res.ok) {
      console.error("Server rejected mode:", res.status);
      return;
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

function connect() {
  const ws = new WebSocket(`ws://${location.host}/ws`);

  ws.onopen = () => {
    statusLabel.textContent = "Connected";
    statusLabel.classList.add("ok");
  };

  // Messages are {"type": ..., "data": ...}. This page only cares about
  // "state"; other types (like timer ticks) are ignored for now.
  ws.onmessage = (event) => {
    const msg = JSON.parse(event.data);
    if (msg.type === "state") render(msg.data);
  };

  ws.onclose = () => {
    statusLabel.textContent = "Reconnecting...";
    statusLabel.classList.remove("ok");
    setTimeout(connect, 1000);
  };
}

connect();
