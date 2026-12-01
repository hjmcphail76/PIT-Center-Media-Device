const dot = document.getElementById("dot");
const screens = document.querySelectorAll(".screen");

// Show the screen whose id matches the mode, hide all the others.
function renderSelectedMode(state) {
  screens.forEach((el) => {
    el.hidden = el.id !== state.mode;
  });
}

const FLL_VIEWS = ["fll-sheet", "fll-timer"];

// Show one FLL subview by id and hide the other(s).
function showFllView(viewId) {
  FLL_VIEWS.forEach((id) => {
    document.getElementById(id).hidden = id !== viewId;
  });
}

function setFllTimer(text) {
  document.getElementById("fll-timer-label").textContent = text;
}

// 150 -> "2:30". The server sends plain seconds; the page decides how to show them.
function formatTime(totalSeconds) {
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${minutes}:${String(seconds).padStart(2, "0")}`;
}

// A full state message: update the top-level screen AND the FLL subview.
function onState(state) {
  renderSelectedMode(state);
  showFllView(state.fll_view);
  fitSheet(); // the table may just have become visible, which is when it can be measured
}

// One table row from a list of cell strings. cellTag is "th" or "td".
// textContent (not innerHTML) so a cell can never inject HTML into the page.
function makeRow(cells, cellTag) {
  const tr = document.createElement("tr");
  cells.forEach((text) => {
    const cell = document.createElement(cellTag);
    cell.textContent = text;
    tr.appendChild(cell);
  });
  return tr;
}

// Rebuild the whole table each time the server sends new sheet data.
// The first row is the header.
function onSheet(data) {
  const table = document.getElementById("sheet-table");
  table.replaceChildren();
  if (data.rows.length === 0) return;

  const [header, ...body] = data.rows;
  const thead = document.createElement("thead");
  thead.appendChild(makeRow(header, "th"));
  const tbody = document.createElement("tbody");
  body.forEach((row) => tbody.appendChild(makeRow(row, "td")));
  table.append(thead, tbody);

  // Tell the CSS how many rows there are so it can size the rows to fit.
  table.style.setProperty("--rows", data.rows.length);

  fitSheet();
}

// Heights are handled by CSS (fixed row heights). Widths can't be, because
// columns vary: a team name is far wider than a score. So we measure the table
// at full size and, if it's wider than the screen, shrink the text to match.
function fitSheet() {
  const table = document.getElementById("sheet-table");
  // A hidden element has no size to measure. This runs again when it's shown.
  if (table.offsetWidth === 0) return;

  table.style.setProperty("--scale", 1); // measure at full size first
  const room = window.innerWidth * 0.96;
  const scale = Math.min(1, room / table.offsetWidth);
  table.style.setProperty("--scale", scale);
}

// Redo the fit if the window size changes.
window.addEventListener("resize", fitSheet);

function onTimerTick(data) {
  setFllTimer(formatTime(data.remaining));
}

function handleMessage(event) {
  const msg = JSON.parse(event.data);
  const handler = handlers[msg.type];
  if (handler) {
    handler(msg.data);
  } else {
    console.warn("Unknown message type:", msg.type);
  }
}


const handlers = {
  state: onState, //what page/mode is active and what method to call to handle incoming data
  timer_tick: onTimerTick, //what to do when the timer ticks
  sheet: onSheet, //new spreadsheet rows from the server
};

// Connect to the server's WebSocket. If it drops, retry after 1 second.
function connect() {
  const ws = new WebSocket(`ws://${location.host}/ws`);

  ws.onopen = () => dot.classList.add("ok");

  // Messages look like {"type": "state", "data": {...}} -- see handlers above.
  ws.onmessage = handleMessage;

  ws.onclose = () => {
    dot.classList.remove("ok");
    setTimeout(connect, 1000);
  };

}

connect();