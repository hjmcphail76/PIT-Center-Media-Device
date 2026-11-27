const dot = document.getElementById("dot");
const screens = document.querySelectorAll(".screen");

// Show the screen whose id matches the mode, hide all the others.
function renderSelectedMode(state) {
  screens.forEach((el) => {
    el.hidden = el.id !== state.mode;
  });
}

// Connect to the server's WebSocket. If it drops, retry after 1 second.
function connect() {
  const ws = new WebSocket(`ws://${location.host}/ws`);

  ws.onopen = () => dot.classList.add("ok");

  // The server sends the full state as JSON, e.g. {"mode": "splash", ...}
  ws.onmessage = (event) => renderSelectedMode(JSON.parse(event.data));

  ws.onclose = () => {
    dot.classList.remove("ok");
    setTimeout(connect, 1000);
  };
}

connect();