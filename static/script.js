const startBtn = document.getElementById("start");
const urlInput = document.getElementById("url");
const qualitySelect = document.getElementById("quality");
const jobsDiv = document.getElementById("jobs");

function createJobElement(id, url) {
  const div = document.createElement("div");
  div.className = "job";
  div.id = `job-${id}`;
  div.innerHTML = `
    <div class="meta">
      <div><strong>Job:</strong> ${id.slice(0,8)} <span class="small"> - ${url}</span></div>
      <div class="small" id="info-${id}">Queued</div>
    </div>
    <div class="progress"><i id="bar-${id}"></i></div>
    <div style="margin-top:8px;"><a id="link-${id}" class="download-btn" style="display:none">Download</a></div>
  `;
  jobsDiv.prepend(div);
  return div;
}

async function pollStatus(job_id) {
  const infoEl = document.getElementById(`info-${job_id}`);
  const barEl = document.getElementById(`bar-${job_id}`);
  const linkEl = document.getElementById(`link-${job_id}`);
  try {
    const res = await fetch(`/status/${job_id}`);
    const j = await res.json();
    if(!j.ok) {
      infoEl.textContent = j.error || "Error";
      return;
    }
    infoEl.textContent = `${j.state} ${j.info ? "• "+j.info : ""}`;
    barEl.style.width = (j.progress||0) + "%";

    if (j.state === "finished" && j.file) {
      linkEl.href = `/file/${job_id}`;
      linkEl.style.display = "inline-block";
      linkEl.textContent = "Download file";
      return;
    }
    if (j.state === "error") {
      infoEl.textContent = "Error: " + (j.info||"");
      return;
    }
    // continue polling
    setTimeout(()=> pollStatus(job_id), 1200);
  } catch (err) {
    if(infoEl) infoEl.textContent = "Network error";
  }
}

startBtn.addEventListener("click", async () => {
  const url = urlInput.value.trim();
  const quality = qualitySelect.value;
  if(!url) { alert("Enter a URL"); return; }
  startBtn.disabled = true;
  startBtn.textContent = "Starting...";
  try {
    const res = await fetch("/start", {
      method: "POST",
      headers: {"Content-Type":"application/json"},
      body: JSON.stringify({url, quality})
    });
    const j = await res.json();
    if(!j.ok) { alert(j.error || "Failed to start"); startBtn.disabled=false; startBtn.textContent="Start Download"; return; }
    const jobEl = createJobElement(j.job_id, url);
    pollStatus(j.job_id);
  } catch (e) {
    alert("Network error");
  } finally {
    startBtn.disabled = false;
    startBtn.textContent = "Start Download";
  }
});
