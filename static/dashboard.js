(() => {
  const statusBadge = document.getElementById("live-status-badge");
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

  const enrollForm = document.getElementById("enroll-form");
  const enrollMessage = document.getElementById("enroll-message");
  const studentsTbody = document.getElementById("students-tbody");
  const rosterCountEl = document.getElementById("roster-count");

  const attendanceTbody = document.getElementById("attendance-tbody");
  const attendanceSearchInput = document.getElementById("attendance-search");

  let mediaStream = null;
  let autoScanTimer = null;
  let scanInFlight = false;
  let lastBeepEventId = -1;
  let latestRecords = [];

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
      // Ignore browser autoplay restrictions until user interacts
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

  async function refreshAttendance() {
    try {
      const resp = await fetch("/api/attendance");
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
    try {
      const resp = await fetch("/api/state");
      if (!resp.ok) return;
      const state = await resp.json();
      applyRecognitionState(state);
    } catch {
      // Skip transient polling errors
    }
  }

  async function refreshStudents() {
    try {
      const resp = await fetch("/api/students");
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
    if (scanInFlight) return;
    scanInFlight = true;
    try {
      const form = new FormData();
      form.append("frame", blob, filename);
      const resp = await fetch("/api/frame", { method: "POST", body: form });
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
    const resp = await fetch("/api/state/reset", { method: "POST" });
    if (resp.ok) {
      const state = await resp.json();
      applyRecognitionState(state);
    }
  });

  async function submitEnrollment(imageBlob, filename) {
    const name = document.getElementById("student-name").value.trim();
    const roll = document.getElementById("student-roll").value.trim();
    const room = document.getElementById("student-room").value.trim();

    if (!name || !roll) {
      enrollMessage.className = "form-message err";
      enrollMessage.textContent = "Please enter both student name and roll number.";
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
      const resp = await fetch("/api/students", { method: "POST", body: form });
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
    if (!file) {
      enrollMessage.className = "form-message err";
      enrollMessage.textContent = "Select a face photo or click Use Live Camera Snapshot.";
      return;
    }
    await submitEnrollment(file, file.name);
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
    const id = btn.dataset.studentId;
    const name = btn.dataset.studentName || "this student";
    if (!window.confirm(`Remove ${name} and their attendance records?`)) return;

    const resp = await fetch(`/api/students/${id}`, { method: "DELETE" });
    if (resp.ok) {
      await refreshStudents();
      await refreshAttendance();
    }
  });

  attendanceSearchInput.addEventListener("input", () => {
    renderAttendanceRows(latestRecords);
  });

  // Format SSR timestamps immediately and start periodic live sync
  document.querySelectorAll(".utc-time").forEach((cell) => {
    cell.textContent = formatLocalTime(cell.dataset.iso);
  });

  refreshAttendance();
  setInterval(refreshStateOnly, 1000);
  setInterval(refreshAttendance, 3000);
})();
