/* Advisor Approval Portal Controller — Screen 6 (Feature F7, UC-09, UC-10) */

(function () {
  const U = window.AppUtils;
  const api = window.ApiClient;

  const GRADE_POINTS = {
    AA: 4.0,
    BA: 3.5,
    BB: 3.0,
    CB: 2.5,
    CC: 2.0,
    DC: 1.5,
    DD: 1.0,
    FF: 0.0,
    DZ: 0.0,
  };

  const state = {
    advisees: {},
    courseAkts: {},
    requests: [],
    selectedRequestId: null,
    selectedDetail: null,
    transcriptVisible: false,
    transcriptCache: new Map(), // student_id -> rows
  };

  /* Logout (FR-06 / BR-04) */
  document.getElementById("logout-btn").addEventListener("click", async () => {
    try {
      await api.post("/api/auth/logout/", {});
    } catch (_err) {
      /* proceed */
    }
    window.location.href = "/login/";
  });

  function adviseeDisplay(studentId) {
    const info = state.advisees[String(studentId)];
    if (!info) {
      return { name: `Student #${studentId}`, number: `ID ${studentId}`, email: "" };
    }
    return { name: info.full_name, number: info.student_number, email: info.email };
  }

  /* Render Oldest-First Pending Queue (FR-25 / BR-15) */
  function renderQueue() {
    const host = document.getElementById("advisor-queue-list");
    const count = state.requests.length;

    document.getElementById("queue-header-count").textContent = String(count);
    const pill = document.getElementById("advisor-pending-pill");
    pill.textContent = `${count} Pending · Oldest First`;
    pill.className = `header-pill tabular ${count > 0 ? "pill-closed" : "pill-open"}`;

    if (count === 0) {
      host.innerHTML = `<div class="empty-state" style="border:1px dashed var(--color-border);border-radius:var(--radius-md);padding:24px;">No pending advisee requests in your queue.</div>`;
      state.selectedRequestId = null;
      state.selectedDetail = null;
      document.getElementById("advisor-detail-empty").style.display = "block";
      document.getElementById("advisor-detail-panel").style.display = "none";
      return;
    }

    host.innerHTML = state.requests
      .map((req) => {
        const adv = adviseeDisplay(req.student_id);
        const selected = req.request_id === state.selectedRequestId;
        const val = req.validation || { valid: true, errors: [] };
        const sectionCount = (req.items || []).length;
        const totalAkts = (req.items || []).reduce((acc, it) => {
          const cid = it.section && it.section.course_id;
          return acc + Number(state.courseAkts[String(cid)] || 0);
        }, 0);

        const validationBadge = val.valid
          ? `<span class="badge badge-success">Validation: All Rules Passed &#10003;</span>`
          : `<span class="badge badge-danger">Validation: ${val.errors.length} Issue(s) (${val.errors
              .map((e) => U.escapeHtml(e.rule_id))
              .join(", ")}) &#10007;</span>`;

        return `
          <button type="button" class="queue-card ${selected ? "selected" : ""}" data-req-id="${req.request_id}">
            <div class="queue-card-top">
              <div class="queue-card-title">#${req.request_id} &middot; ${U.escapeHtml(adv.name)} <span class="tabular" style="font-weight:500;color:var(--color-text-muted);">(${U.escapeHtml(adv.number)})</span></div>
              <span class="badge ${req.request_type === "DROP" ? "badge-warning" : "badge-primary"}">${U.escapeHtml(
          req.request_type
        )}</span>
            </div>
            <div class="queue-card-meta tabular">
              Term: ${U.escapeHtml(req.term)} &middot; ${sectionCount} section(s)${
          totalAkts ? ` (${totalAkts} AKTS)` : ""
        } &middot; Submitted: ${U.formatDateTimeDMY(req.submitted_at)}
            </div>
            <div>${validationBadge}</div>
          </button>
        `;
      })
      .join("");

    host.querySelectorAll(".queue-card").forEach((card) => {
      card.addEventListener("click", () => selectRequest(Number(card.getAttribute("data-req-id"))));
    });
  }

  /* Select & Inspect Request Detail (GET /api/advisor/requests/{id}/ — FR-26) */
  async function selectRequest(requestId) {
    state.selectedRequestId = requestId;
    state.transcriptVisible = false;
    document.getElementById("transcript-container").style.display = "none";
    document.getElementById("toggle-transcript-btn").textContent = "View Student Transcript (UC-10)";
    document.getElementById("advisor-feedback-note").value = "";
    document.getElementById("decision-alerts").innerHTML = "";
    renderQueue();

    try {
      const detail = await api.get(`/api/advisor/requests/${requestId}/`);
      state.selectedDetail = detail;
      renderRequestDetail(detail);
    } catch (err) {
      U.renderAlertsInto(
        document.getElementById("advisor-global-alerts"),
        err.errors || api.normalizeErrors(err.data, err.status),
        "danger"
      );
    }
  }

  function renderRequestDetail(req) {
    document.getElementById("advisor-detail-empty").style.display = "none";
    document.getElementById("advisor-detail-panel").style.display = "block";

    const adv = adviseeDisplay(req.student_id);
    document.getElementById("detail-heading").textContent = `Request #${req.request_id} — ${adv.name} (${adv.number})`;
    document.getElementById("detail-subheading").textContent = `Term: ${req.term} · Submitted: ${U.formatDateTimeDMY(
      req.submitted_at
    )}${adv.email ? ` · ${adv.email}` : ""}`;

    const val = req.validation || { valid: true, errors: [] };
    document.getElementById("detail-badges").innerHTML = `
      <span class="badge ${req.request_type === "DROP" ? "badge-warning" : "badge-primary"}">${U.escapeHtml(
      req.request_type
    )}</span>
      ${U.statusBadgeHtml(req.status)}
      ${
        val.valid
          ? `<span class="badge badge-success">Validation Passed &#10003;</span>`
          : `<span class="badge badge-danger">${val.errors.length} Validation Issue(s)</span>`
      }
    `;

    U.renderAlertsInto(document.getElementById("detail-validation-alerts"), val.errors || [], "danger");

    const sectionsBody = document.getElementById("detail-sections-tbody");
    const items = req.items || [];
    sectionsBody.innerHTML = items
      .map((it) => {
        const s = it.section;
        const akts = state.courseAkts[String(s.course_id)];
        const isFull = s.available_seats <= 0;
        const seatBadge = isFull
          ? `<span class="badge badge-danger tabular">${s.enrolled_count} / ${s.capacity} (Full)</span>`
          : `<span class="badge badge-success tabular">${s.enrolled_count} / ${s.capacity} (${s.available_seats} left)</span>`;
        return `
          <tr>
            <td class="tabular"><strong>${U.escapeHtml(s.course_code)}-${U.escapeHtml(s.section_no)}</strong></td>
            <td>${U.escapeHtml(s.course_title)}</td>
            <td class="tabular">${akts !== undefined ? U.formatAkts(akts) : "—"}</td>
            <td class="tabular">${U.escapeHtml(U.formatScheduleList(s.schedules))}</td>
            <td>${seatBadge}</td>
          </tr>
        `;
      })
      .join("");

    document.getElementById("transcript-summary-line").textContent =
      'Click "View Student Transcript (UC-10)" to inspect term-by-term courses, grades, AKTS, and CGPA.';
  }

  /* Student Transcript Inspection (GET /api/advisor/students/{id}/transcript/ — UC-10 / FR-26) */
  document.getElementById("toggle-transcript-btn").addEventListener("click", async () => {
    if (!state.selectedDetail) return;
    const container = document.getElementById("transcript-container");
    const btn = document.getElementById("toggle-transcript-btn");

    if (state.transcriptVisible) {
      state.transcriptVisible = false;
      container.style.display = "none";
      btn.textContent = "View Student Transcript (UC-10)";
      return;
    }

    const studentId = state.selectedDetail.student_id;
    btn.disabled = true;
    btn.textContent = "Loading Transcript...";
    try {
      const rows = await api.get(`/api/advisor/students/${studentId}/transcript/`);
      state.transcriptCache.set(studentId, rows);
      renderTranscriptTable(rows);
      state.transcriptVisible = true;
      container.style.display = "block";
      btn.textContent = "Hide Student Transcript";
    } catch (err) {
      U.renderAlertsInto(
        document.getElementById("decision-alerts"),
        err.errors || api.normalizeErrors(err.data, err.status),
        "danger"
      );
      btn.textContent = "View Student Transcript (UC-10)";
    } finally {
      btn.disabled = false;
    }
  });

  function renderTranscriptTable(rows) {
    const tbody = document.getElementById("transcript-tbody");
    const summaryLine = document.getElementById("transcript-summary-line");

    if (!Array.isArray(rows) || rows.length === 0) {
      summaryLine.textContent = "Completed: 0 AKTS · CGPA: – (Empty transcript)";
      tbody.innerHTML = `<tr><td colspan="6" class="empty-state">No transcript records on file for this advisee.</td></tr>`;
      return;
    }

    /* Compute latest-attempt CGPA & completed AKTS preview for advisor context */
    const latest = new Map();
    rows.forEach((r) => {
      const prev = latest.get(r.course_id);
      if (!prev || r.attempt_no > prev.attempt_no) {
        latest.set(r.course_id, r);
      }
    });

    let weighted = 0;
    let gradedAkts = 0;
    let passedAkts = 0;
    latest.forEach((r) => {
      const g = r.grade;
      if (g && Object.prototype.hasOwnProperty.call(GRADE_POINTS, g)) {
        weighted += r.akts * GRADE_POINTS[g];
        gradedAkts += r.akts;
        if (GRADE_POINTS[g] > 0) passedAkts += r.akts;
      }
    });
    const cgpaText = gradedAkts > 0 ? (weighted / gradedAkts).toFixed(2) : "–";
    summaryLine.textContent = `Records: ${rows.length} · Latest Passed AKTS: ${passedAkts} AKTS · Computed CGPA: ${cgpaText}`;

    tbody.innerHTML = rows
      .map((r) => {
        const passed = r.grade && GRADE_POINTS[r.grade] > 0;
        const badgeCls = !r.grade ? "badge-neutral" : passed ? "badge-success" : "badge-danger";
        return `
          <tr>
            <td class="tabular"><strong>${U.escapeHtml(r.course_code)}</strong></td>
            <td>${U.escapeHtml(r.course_title)}</td>
            <td class="tabular">${U.escapeHtml(r.term)}</td>
            <td class="tabular">#${r.attempt_no}</td>
            <td class="tabular">${U.formatAkts(r.akts)}</td>
            <td><span class="badge ${badgeCls} tabular">${U.escapeHtml(r.grade || "—")}</span></td>
          </tr>
        `;
      })
      .join("");
  }

  /* Approve / Reject Actions (FR-27, FR-28, FR-29, BR-11, BR-16) */
  async function submitDecision(action) {
    if (!state.selectedDetail) return;
    const reqId = state.selectedDetail.request_id;
    const note = document.getElementById("advisor-feedback-note").value;
    const alertsHost = document.getElementById("decision-alerts");
    alertsHost.innerHTML = "";

    /* Enforce BR-16 in UI before network round-trip */
    if (action === "reject" && !note.trim()) {
      U.renderAlertsInto(alertsHost, [
        {
          rule_id: "BR-16",
          message: "Rejection requires a feedback note.",
          corrective_action: "Explain why the request is rejected so the student knows what to change.",
        },
      ]);
      document.getElementById("advisor-feedback-note").focus();
      return;
    }

    const approveBtn = document.getElementById("approve-request-btn");
    const rejectBtn = document.getElementById("reject-request-btn");
    approveBtn.disabled = true;
    rejectBtn.disabled = true;

    try {
      const decided = await api.post(`/api/advisor/requests/${reqId}/${action}/`, { note });
      U.showToast(
        `Request #${decided.request_id} ${decided.status} and recorded atomically in Approval_Logs.`,
        "success"
      );
      state.selectedRequestId = null;
      state.selectedDetail = null;
      await refreshQueue();
    } catch (err) {
      const errs = err.errors || api.normalizeErrors(err.data, err.status);
      U.renderAlertsInto(alertsHost, errs, "danger");
      U.showToast("Decision could not be completed — request remains PENDING.", "danger");
      /* Refresh selected request detail to reflect latest live seats/validation */
      try {
        const fresh = await api.get(`/api/advisor/requests/${reqId}/`);
        state.selectedDetail = fresh;
        renderRequestDetail(fresh);
      } catch (_ignore) {
        /* ignore */
      }
    } finally {
      approveBtn.disabled = false;
      rejectBtn.disabled = false;
    }
  }

  document.getElementById("approve-request-btn").addEventListener("click", () => submitDecision("approve"));
  document.getElementById("reject-request-btn").addEventListener("click", () => submitDecision("reject"));
  document.getElementById("advisor-refresh-btn").addEventListener("click", async () => {
    await refreshQueue();
    U.showToast("Approval queue refreshed.", "success");
  });

  async function refreshQueue() {
    const globalAlerts = document.getElementById("advisor-global-alerts");
    globalAlerts.innerHTML = "";
    try {
      const [dir, queueData] = await Promise.all([
        api.get("/api/frontend/advisor/advisees/"),
        api.get("/api/advisor/requests/"),
      ]);
      state.advisees = dir.advisees || {};
      state.courseAkts = dir.course_akts || {};
      document.getElementById("advisor-advisee-count").textContent = String(dir.assigned_advisee_count ?? 0);
      state.requests = Array.isArray(queueData.requests) ? queueData.requests : [];

      if (state.requests.length > 0) {
        const stillExists = state.requests.some((r) => r.request_id === state.selectedRequestId);
        const nextId = stillExists ? state.selectedRequestId : state.requests[0].request_id;
        renderQueue();
        await selectRequest(nextId);
      } else {
        renderQueue();
      }
    } catch (err) {
      U.renderAlertsInto(globalAlerts, err.errors || api.normalizeErrors(err.data, err.status), "danger");
    }
  }

  async function init() {
    try {
      await api.get("/api/frontend/bootstrap/");
      await refreshQueue();
    } catch (err) {
      U.renderAlertsInto(
        document.getElementById("advisor-global-alerts"),
        err.errors || api.normalizeErrors(err.data, err.status),
        "danger"
      );
    }
  }

  init();
})();
