
const statusLabel = document.getElementById("status");
const modeButtons = document.querySelectorAll("button[mode]");

function render(state) {
  modeButtons.forEach((b) => {
    b.classList.toggle("active", b.getAttribute("mode") === state.mode);
  });
}

async function setMode(mode) {
  try {
    console.log("Sending mode:", mode);

    const res = await fetch("/api/mode", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode }),
    });

    if (!res.ok) {
      console.error("Server rejected mode:", res.status);
      return;
    }

    console.log("Server response:", await res.json());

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

  ws.onmessage = (event) => render(JSON.parse(event.data));

  ws.onclose = () => {
    statusLabel.textContent = "Reconnecting...";
    statusLabel.classList.remove("ok");
    setTimeout(connect, 1000);
  };
}

connect();
