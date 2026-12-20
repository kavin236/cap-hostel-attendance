(() => {
  const cfg = window.CAP_CONFIG || { staticDemoMode: false, initialApiBase: "" };

  const statusBadge = document.getElementById("live-status-badge");
  const modeChip = document.getElementById("connection-mode-chip");
  const connBannerTitle = document.getElementById("connection-banner-title");
  const connBannerDesc = document.getElementById("connection-banner-desc");
  const backendUrlForm = document.getElementById("backend-url-form");
  const backendUrlInput = document.getElementById("backend-url-input");
  const useDemoModeBtn = document.getElementById("use-demo-mode-btn");

  const totalStudentsEl = document.getElementById("total-students-count");
  const todaysCountEl = document.getElementById("todays-entries-count");
  const latestNameEl = document.getElementById("latest-student-name");
  const latestMetaEl = document.getElementById("latest-student-meta");
  const ledGreen = document.getElementById("led-green");
  const ledRed = document.getElementById("led-red");
  const buzzerIcon = document.getElementById("buzzer-icon");
  const feedbackBanner = document.getElementById("recognition-feedback");
  const beepToggle = document.getElementById("browser-beep-toggle");
  const resetStateBtn = document.getElementById("reset-state-btn");

  const videoEl = document.getElementById("webcam-video");
  const placeholderEl = document.getElementById("camera-placeholder");
  const canvasEl = document.getElementById("capture-canvas");
  const startCameraBtn = document.getElementById("start-camera-btn");
  const stopCameraBtn = document.getElementById("stop-camera-btn");
  const scanOnceBtn = document.getElementById("scan-once-btn");
  const autoScanToggle = document.getElementById("auto-scan-toggle");
  const uploadFrameInput = document.getElementById("upload-frame-input");
  const captureEnrollBtn = document.getElementById("capture-enroll-btn");
  const demoSimBar = document.getElementById("demo-simulation-bar");
  const demoMatchBtn = document.getElementById("demo-match-btn");
  const demoUnknownBtn = document.getElementById("demo-unknown-btn");

  const enrollForm = document.getElementById("enroll-form");
  const enrollMessage = document.getElementById("enroll-message");
  const studentsTbody = document.getElementById("students-tbody");
  const rosterCountEl = document.getElementById("roster-count");

  const attendanceTbody = document.getElementById("attendance-tbody");
  const attendanceSearchInput = document.getElementById("attendance-search");
  const exportCsvLink = document.getElementById("export-csv-link");

  const STORAGE_API_KEY = "cap_backend_api_base";
  const STORAGE_DEMO_KEY = "cap_demo_store_v1";

  let apiBase = "";
  let isDemoMode = Boolean(cfg.staticDemoMode);
  let mediaStream = null;
  let autoScanTimer = null;
  let scanInFlight = false;
  let lastBeepEventId = -1;
  let latestRecords = [];
  let demoResetTimer = null;

  function normalizeBaseUrl(raw) {
    return (raw || "").trim().replace(/\/+$/, "");
  }

  function apiUrl(path) {
    return apiBase ? `${apiBase}${path}` : path;
  }

  function escapeHtml(value) {
    const str = String(value ?? "");
    return str
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatLocalTime(isoString) {
    if (!isoString) return "—";
    const parsed = new Date(isoString);
    if (Number.isNaN(parsed.getTime())) return isoString;
    return parsed.toLocaleString();
  }

  function defaultDemoStore() {
    const now = Date.now();
    const students = [
      { id: 1, name: "Kavien V R", roll_number: "26AM043", room_number: "A-101" },
      { id: 2, name: "Bharathkumar D", roll_number: "26AM012", room_number: "A-102" },
      { id: 3, name: "Praveen K", roll_number: "26EC375", room_number: "B-201" },
      { id: 4, name: "Kavin M", roll_number: "26EC128", room_number: "B-204" },
      { id: 5, name: "Sabari Murugesh S", roll_number: "26IT132", room_number: "C-305" },
    ];
    const records = [
      {
        id: 1,
        student_id: 4,
        student: "Kavin M",
        roll_number: "26EC128",
        room_number: "B-204",
        timestamp: new Date(now - 12 * 60 * 1000).toISOString(),
        status: "recognized",
        confidence: 0.7842,
      },
      {
        id: 2,
        student_id: 1,
        student: "Kavien V R",
        roll_number: "26AM043",
        room_number: "A-101",
        timestamp: new Date(now - 28 * 60 * 1000).toISOString(),
        status: "recognized",
        confidence: 0.8125,
      },
    ];
    return { nextStudentId: 6, nextRecordId: 3, eventId: 1, students, records };
  }

  function loadDemoStore() {
    try {
      const raw = localStorage.getItem(STORAGE_DEMO_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && Array.isArray(parsed.students) && Array.isArray(parsed.records)) {
          return parsed;
        }
      }
    } catch {
      // Fallback to fresh demo seed
    }
    const seed = defaultDemoStore();
    saveDemoStore(seed);
    return seed;
  }

  function saveDemoStore(store) {
    try {
      localStorage.setItem(STORAGE_DEMO_KEY, JSON.stringify(store));
    } catch {
      // Ignore storage quota errors
    }
  }

  function playShortBeep() {
    if (!beepToggle || !beepToggle.checked) return;
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;
    try {
      const ctx = new AudioCtx();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(1950, ctx.currentTime);
      gain.gain.setValueAtTime(0.08, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.16);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.17);
      setTimeout(() => ctx.close().catch(() => {}), 250);
    } catch {
      // Ignore autoplay errors prior to interaction
    }
  }

  function applyRecognitionState(state) {
    const status = state.status || "idle";

    statusBadge.className = `status-badge ${status}`;
    statusBadge.textContent = status.toUpperCase();

    ledGreen.classList.toggle("active", status === "recognized");
    ledRed.classList.toggle("active", status === "unknown");
    buzzerIcon.classList.toggle("active", status === "recognized");

    feedbackBanner.className = `feedback-banner ${status}`;
    if (status === "recognized") {
      latestNameEl.textContent = state.student || "Registered Student";
      const conf = state.confidence != null ? ` • Confidence ${state.confidence}` : "";
      latestMetaEl.textContent = `${state.roll_number || ""}${conf}`;
      feedbackBanner.textContent = `Recognized: ${state.student || "Student"} (${state.roll_number || ""}) — Green LED ON + short beep`;
      if (typeof state.event_id === "number" && state.event_id !== lastBeepEventId) {
        lastBeepEventId = state.event_id;
        playShortBeep();
      }
    } else if (status === "unknown") {
      latestNameEl.textContent = "Unknown Person";
      latestMetaEl.textContent =
        state.confidence != null ? `Best similarity ${state.confidence}` : "Unregistered face";
      feedbackBanner.textContent =
        "Unknown individual detected — Red LED ON, buzzer silent, no attendance recorded.";
    } else {
      latestNameEl.textContent = "Awaiting Face";
      latestMetaEl.textContent = "Monitoring point idle";
      feedbackBanner.textContent =
        "System idle — waiting for person at hostel monitoring point.";
    }
  }

  function renderAttendanceRows(records) {
    const query = (attendanceSearchInput.value || "").trim().toLowerCase();
    const filtered = query
      ? records.filter(
          (r) =>
            (r.student || "").toLowerCase().includes(query) ||
            (r.roll_number || "").toLowerCase().includes(query) ||
            (r.room_number || "").toLowerCase().includes(query)
        )
      : records;

    if (!filtered.length) {
      attendanceTbody.innerHTML =
        '<tr class="empty-row"><td colspan="6">No attendance entries match the current filter.</td></tr>';
      return;
    }

    attendanceTbody.innerHTML = filtered
      .map(
        (rec) => `
      <tr>
        <td>${escapeHtml(rec.student)}</td>
        <td><code>${escapeHtml(rec.roll_number)}</code></td>
        <td>${escapeHtml(rec.room_number || "—")}</td>
        <td>${escapeHtml(formatLocalTime(rec.timestamp))}</td>
        <td>${rec.confidence != null ? escapeHtml(rec.confidence) : "—"}</td>
        <td><span class="status-badge ${escapeHtml(rec.status)}">${escapeHtml(
          (rec.status || "recognized").replace(/^./, (c) => c.toUpperCase())
        )}</span></td>
      </tr>`
      )
      .join("");
  }

  function renderStudentsTable(students) {
    rosterCountEl.textContent = String(students.length);
    if (!students.length) {
      studentsTbody.innerHTML =
        '<tr class="empty-row"><td colspan="4">No students registered yet. Add a student above to test matching.</td></tr>';
      return;
    }

    studentsTbody.innerHTML = students
      .map(
        (s) => `
      <tr>
        <td>${escapeHtml(s.name)}</td>
        <td><code>${escapeHtml(s.roll_number)}</code></td>
        <td>${escapeHtml(s.room_number || "—")}</td>
        <td>
          <button
            type="button"
            class="btn-danger-sm delete-student-btn"
            data-student-id="${escapeHtml(s.id)}"
            data-student-name="${escapeHtml(s.name)}"
          >Remove</button>
        </td>
      </tr>`
      )
      .join("");
  }

  function updateConnectionUi() {
    if (isDemoMode) {
      if (modeChip) {
        modeChip.className = "model-chip pending";
        modeChip.textContent = "Static Demo Mode (Browser)";
      }
      if (demoSimBar) demoSimBar.classList.remove("hidden-in-server");
      if (connBannerTitle) connBannerTitle.textContent = "Interactive Browser Preview (Demo Mode)";
      if (connBannerDesc) {
        connBannerDesc.textContent =
          "Running in browser demo mode on GitHub Pages. Connect a live Flask + OpenCV backend URL for real YuNet + SFace inference.";
      }
      if (exportCsvLink) exportCsvLink.setAttribute("href", "#export-csv");
    } else {
      if (modeChip) {
        modeChip.className = "model-chip ready";
        modeChip.textContent = apiBase ? "Live Cloud Backend Connected" : "YuNet + SFace Ready";
      }
      if (demoSimBar && cfg.staticDemoMode) {
        demoSimBar.classList.add("hidden-in-server");
      }
      if (connBannerTitle) connBannerTitle.textContent = "Connected to Live Flask + OpenCV Backend";
      if (connBannerDesc) {
        connBannerDesc.textContent = apiBase
          ? `Streaming live recognition & attendance via ${apiBase}`
          : "Running directly on the Flask + OpenCV server.";
      }
      if (exportCsvLink) exportCsvLink.setAttribute("href", apiUrl("/api/attendance/export"));
    }
  }

  function renderDemoView() {
    const store = loadDemoStore();
    totalStudentsEl.textContent = String(store.students.length);
    todaysCountEl.textContent = String(store.records.length);
    latestRecords = store.records;
    renderStudentsTable(store.students);
    renderAttendanceRows(store.records);
  }

  function scheduleDemoIdleReset() {
    if (demoResetTimer) clearTimeout(demoResetTimer);
    demoResetTimer = setTimeout(() => {
      if (isDemoMode) applyRecognitionState({ status: "idle" });
    }, 5000);
  }

  function triggerDemoMatch() {
    const store = loadDemoStore();
    if (!store.students.length) {
      feedbackBanner.className = "feedback-banner unknown";
      feedbackBanner.textContent = "Register at least one student first to simulate a match.";
      return;
    }
    const chosen = store.students[Math.floor(Math.random() * store.students.length)];
    const confidence = Number((0.68 + Math.random() * 0.22).toFixed(4));
    const entry = {
      id: store.nextRecordId++,
      student_id: chosen.id,
      student: chosen.name,
      roll_number: chosen.roll_number,
      room_number: chosen.room_number,
      timestamp: new Date().toISOString(),
      status: "recognized",
      confidence,
    };
    store.records.unshift(entry);
    store.eventId += 1;
    saveDemoStore(store);

    renderDemoView();
    applyRecognitionState({
      status: "recognized",
      student: chosen.name,
      roll_number: chosen.roll_number,
      confidence,
      event_id: store.eventId,
    });
    scheduleDemoIdleReset();
  }

  function triggerDemoUnknown() {
    const store = loadDemoStore();
    store.eventId += 1;
    saveDemoStore(store);
    applyRecognitionState({
      status: "unknown",
      confidence: 0.184,
      event_id: store.eventId,
    });
    scheduleDemoIdleReset();
  }

  async function refreshAttendance() {
    if (isDemoMode) {
      renderDemoView();
      return;
    }
    try {
      const resp = await fetch(apiUrl("/api/attendance"));
      if (!resp.ok) return;
      const data = await resp.json();
      totalStudentsEl.textContent = String(data.total_students ?? 0);
      todaysCountEl.textContent = String(data.todays_count ?? 0);
      latestRecords = data.attendance_records || [];
      renderAttendanceRows(latestRecords);
      if (data.current_state) {
        applyRecognitionState(data.current_state);
      }
    } catch {
      // Skip transient polling errors
    }
  }

  async function refreshStateOnly() {
    if (isDemoMode) return;
    try {
      const resp = await fetch(apiUrl("/api/state"));
      if (!resp.ok) return;
      const state = await resp.json();
      applyRecognitionState(state);
    } catch {
      // Skip transient polling errors
    }
  }

  async function refreshStudents() {
    if (isDemoMode) {
      renderDemoView();
      return;
    }
    try {
      const resp = await fetch(apiUrl("/api/students"));
      if (!resp.ok) return;
      const data = await resp.json();
      renderStudentsTable(data.students || []);
      totalStudentsEl.textContent = String(data.total ?? 0);
    } catch {
      // Skip transient errors
    }
  }

  function captureVideoBlob() {
    return new Promise((resolve, reject) => {
      if (!mediaStream || !videoEl.videoWidth || !videoEl.videoHeight) {
        reject(new Error("Camera stream is not ready yet."));
        return;
      }
      canvasEl.width = videoEl.videoWidth;
      canvasEl.height = videoEl.videoHeight;
      const ctx = canvasEl.getContext("2d");
      ctx.drawImage(videoEl, 0, 0, canvasEl.width, canvasEl.height);
      canvasEl.toBlob(
        (blob) => {
          if (!blob) reject(new Error("Failed to encode webcam snapshot."));
          else resolve(blob);
        },
        "image/jpeg",
        0.88
      );
    });
  }

  async function submitFrameBlob(blob, filename = "frame.jpg") {
    if (isDemoMode) {
      triggerDemoMatch();
      return;
    }
    if (scanInFlight) return;
    scanInFlight = true;
    try {
      const form = new FormData();
      form.append("frame", blob, filename);
      const resp = await fetch(apiUrl("/api/frame"), { method: "POST", body: form });
      const data = await resp.json();
      if (!resp.ok) {
        feedbackBanner.className = "feedback-banner unknown";
        feedbackBanner.textContent = data.error || "Failed to analyze frame.";
        return;
      }
      applyRecognitionState(data);
      if (data.recorded) {
        await refreshAttendance();
      }
    } catch (err) {
      feedbackBanner.className = "feedback-banner unknown";
      feedbackBanner.textContent = `Frame submission error: ${err.message}`;
    } finally {
      scanInFlight = false;
    }
  }

  async function startCamera() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      feedbackBanner.className = "feedback-banner unknown";
      feedbackBanner.textContent = "Browser webcam API unavailable. Use Upload Test Photo instead.";
      return;
    }
    try {
      mediaStream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "user", width: { ideal: 640 }, height: { ideal: 480 } },
        audio: false,
      });
      videoEl.srcObject = mediaStream;
      videoEl.style.display = "block";
      placeholderEl.style.display = "none";
      startCameraBtn.disabled = true;
      stopCameraBtn.disabled = false;
      scanOnceBtn.disabled = false;
      autoScanToggle.disabled = false;
      captureEnrollBtn.disabled = false;
    } catch (err) {
      feedbackBanner.className = "feedback-banner unknown";
      feedbackBanner.textContent = `Unable to open webcam: ${err.message}`;
    }
  }

  function stopCamera() {
    if (autoScanTimer) {
      clearInterval(autoScanTimer);
      autoScanTimer = null;
    }
    autoScanToggle.checked = false;
    autoScanToggle.disabled = true;
    scanOnceBtn.disabled = true;
    stopCameraBtn.disabled = true;
    captureEnrollBtn.disabled = true;
    startCameraBtn.disabled = false;

    if (mediaStream) {
      mediaStream.getTracks().forEach((track) => track.stop());
      mediaStream = null;
    }
    videoEl.srcObject = null;
    videoEl.style.display = "none";
    placeholderEl.style.display = "block";
  }

  async function connectToBackend(url) {
    const normalized = normalizeBaseUrl(url);
    if (!normalized) return false;
    try {
      const resp = await fetch(`${normalized}/health`);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const health = await resp.json();
      if (health.status !== "ok") throw new Error("Unexpected /health response");

      apiBase = normalized;
      isDemoMode = false;
      try {
        localStorage.setItem(STORAGE_API_KEY, normalized);
      } catch {
        // Ignore storage restrictions
      }
      updateConnectionUi();
      await refreshStudents();
      await refreshAttendance();
      return true;
    } catch (err) {
      feedbackBanner.className = "feedback-banner unknown";
      feedbackBanner.textContent = `Could not connect to backend (${normalized}): ${err.message}. Staying in Demo Mode.`;
      return false;
    }
  }

  if (backendUrlForm) {
    backendUrlForm.addEventListener("submit", async (evt) => {
      evt.preventDefault();
      await connectToBackend(backendUrlInput.value);
    });
  }

  if (useDemoModeBtn) {
    useDemoModeBtn.addEventListener("click", () => {
      apiBase = "";
      isDemoMode = true;
      try {
        localStorage.removeItem(STORAGE_API_KEY);
      } catch {
        // Ignore
      }
      updateConnectionUi();
      renderDemoView();
      applyRecognitionState({ status: "idle" });
    });
  }

  if (demoMatchBtn) demoMatchBtn.addEventListener("click", triggerDemoMatch);
  if (demoUnknownBtn) demoUnknownBtn.addEventListener("click", triggerDemoUnknown);

  startCameraBtn.addEventListener("click", startCamera);
  stopCameraBtn.addEventListener("click", stopCamera);

  scanOnceBtn.addEventListener("click", async () => {
    try {
      const blob = await captureVideoBlob();
      await submitFrameBlob(blob);
    } catch (err) {
      feedbackBanner.textContent = err.message;
    }
  });

  autoScanToggle.addEventListener("change", () => {
    if (autoScanToggle.checked) {
      autoScanTimer = setInterval(async () => {
        if (!mediaStream || scanInFlight) return;
        try {
          const blob = await captureVideoBlob();
          await submitFrameBlob(blob);
        } catch {
          // Ignore unready frames
        }
      }, 1500);
    } else if (autoScanTimer) {
      clearInterval(autoScanTimer);
      autoScanTimer = null;
    }
  });

  uploadFrameInput.addEventListener("change", async () => {
    const file = uploadFrameInput.files && uploadFrameInput.files[0];
    if (!file) return;
    await submitFrameBlob(file, file.name);
    uploadFrameInput.value = "";
  });

  resetStateBtn.addEventListener("click", async () => {
    if (isDemoMode) {
      applyRecognitionState({ status: "idle" });
      return;
    }
    const resp = await fetch(apiUrl("/api/state/reset"), { method: "POST" });
    if (resp.ok) {
      const state = await resp.json();
      applyRecognitionState(state);
    }
  });

  async function submitEnrollment(imageBlob, filename) {
    const name = document.getElementById("student-name").value.trim();
    const roll = document.getElementById("student-roll").value.trim().toUpperCase();
    const room = document.getElementById("student-room").value.trim();

    if (!name || !roll) {
      enrollMessage.className = "form-message err";
      enrollMessage.textContent = "Please enter both student name and roll number.";
      return;
    }

    if (isDemoMode) {
      const store = loadDemoStore();
      if (store.students.some((s) => s.roll_number === roll)) {
        enrollMessage.className = "form-message err";
        enrollMessage.textContent = `Roll number '${roll}' is already registered in Demo Mode.`;
        return;
      }
      store.students.push({
        id: store.nextStudentId++,
        name,
        roll_number: roll,
        room_number: room,
      });
      saveDemoStore(store);
      enrollMessage.className = "form-message ok";
      enrollMessage.textContent = `Registered ${name} (${roll}) in Demo Mode.`;
      enrollForm.reset();
      renderDemoView();
      return;
    }

    if (!imageBlob) {
      enrollMessage.className = "form-message err";
      enrollMessage.textContent = "Select a face photo or click Use Live Camera Snapshot.";
      return;
    }

    const form = new FormData();
    form.append("name", name);
    form.append("roll_number", roll);
    form.append("room_number", room);
    form.append("image", imageBlob, filename);

    enrollMessage.className = "form-message";
    enrollMessage.textContent = "Extracting SFace facial embedding...";

    try {
      const resp = await fetch(apiUrl("/api/students"), { method: "POST", body: form });
      const data = await resp.json();
      if (!resp.ok) {
        enrollMessage.className = "form-message err";
        enrollMessage.textContent = data.error || "Registration failed.";
        return;
      }
      enrollMessage.className = "form-message ok";
      enrollMessage.textContent = `Registered ${data.student.name} (${data.student.roll_number}).`;
      enrollForm.reset();
      await refreshStudents();
    } catch (err) {
      enrollMessage.className = "form-message err";
      enrollMessage.textContent = `Network error: ${err.message}`;
    }
  }

  enrollForm.addEventListener("submit", async (evt) => {
    evt.preventDefault();
    const photoInput = document.getElementById("student-photo");
    const file = photoInput.files && photoInput.files[0];
    if (!file && !isDemoMode) {
      enrollMessage.className = "form-message err";
      enrollMessage.textContent = "Select a face photo or click Use Live Camera Snapshot.";
      return;
    }
    await submitEnrollment(file || null, file ? file.name : "demo.jpg");
  });

  captureEnrollBtn.addEventListener("click", async () => {
    try {
      const blob = await captureVideoBlob();
      await submitEnrollment(blob, "webcam-enroll.jpg");
    } catch (err) {
      enrollMessage.className = "form-message err";
      enrollMessage.textContent = err.message;
    }
  });

  studentsTbody.addEventListener("click", async (evt) => {
    const btn = evt.target.closest(".delete-student-btn");
    if (!btn) return;
    const id = Number(btn.dataset.studentId);
    const name = btn.dataset.studentName || "this student";
    if (!window.confirm(`Remove ${name} and their attendance records?`)) return;

    if (isDemoMode) {
      const store = loadDemoStore();
      store.students = store.students.filter((s) => s.id !== id);
      store.records = store.records.filter((r) => r.student_id !== id);
      saveDemoStore(store);
      renderDemoView();
      return;
    }

    const resp = await fetch(apiUrl(`/api/students/${id}`), { method: "DELETE" });
    if (resp.ok) {
      await refreshStudents();
      await refreshAttendance();
    }
  });

  attendanceSearchInput.addEventListener("input", () => {
    renderAttendanceRows(latestRecords);
  });

  if (exportCsvLink) {
    exportCsvLink.addEventListener("click", (evt) => {
      if (!isDemoMode) return;
      evt.preventDefault();
      const safeCell = (val) => {
        const s = val == null ? "" : String(val);
        const guarded = s && ["=", "+", "-", "@"].includes(s[0]) ? `'${s}` : s;
        return `"${guarded.replace(/"/g, '""')}"`;
      };
      const rows = [
        ["ID", "Student", "Roll Number", "Room", "Timestamp (ISO)", "Status", "Confidence"].join(","),
        ...latestRecords.map((r) =>
          [
            safeCell(r.id),
            safeCell(r.student),
            safeCell(r.roll_number),
            safeCell(r.room_number),
            safeCell(r.timestamp),
            safeCell(r.status),
            safeCell(r.confidence),
          ].join(",")
        ),
      ];
      const blob = new Blob([rows.join("\n")], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "cap_attendance_demo_records.csv";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    });
  }

  document.querySelectorAll(".utc-time").forEach((cell) => {
    cell.textContent = formatLocalTime(cell.dataset.iso);
  });

  async function init() {
    const queryApi = new URLSearchParams(window.location.search).get("api");
    let savedApi = "";
    try {
      savedApi = localStorage.getItem(STORAGE_API_KEY) || "";
    } catch {
      savedApi = "";
    }
    const candidateApi = normalizeBaseUrl(queryApi || cfg.initialApiBase || savedApi);

    if (cfg.staticDemoMode && candidateApi) {
      if (backendUrlInput) backendUrlInput.value = candidateApi;
      const connected = await connectToBackend(candidateApi);
      if (!connected) {
        isDemoMode = true;
        updateConnectionUi();
        renderDemoView();
      }
    } else if (cfg.staticDemoMode) {
      isDemoMode = true;
      updateConnectionUi();
      renderDemoView();
    } else {
      isDemoMode = false;
      updateConnectionUi();
      await refreshAttendance();
    }

    setInterval(refreshStateOnly, 1000);
    setInterval(refreshAttendance, 3000);
  }

  init();
})();
