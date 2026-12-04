/* Shared Formatting, Escaping, Modal & Alert Utilities (NFR-06, NFR-12) */

window.AppUtils = (function () {
  const WEEKDAYS = {
    1: "Mon",
    2: "Tue",
    3: "Wed",
    4: "Thu",
    5: "Fri",
    6: "Sat",
    7: "Sun",
  };

  function escapeHtml(value) {
    if (value === null || value === undefined) return "";
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function pad2(num) {
    return String(num).padStart(2, "0");
  }

  /* Format ISO timestamp -> DD.MM.YYYY (NFR-12) */
  function formatDateDMY(isoString) {
    if (!isoString) return "—";
    const dt = new Date(isoString);
    if (Number.isNaN(dt.getTime())) return String(isoString);
    return `${pad2(dt.getDate())}.${pad2(dt.getMonth() + 1)}.${dt.getFullYear()}`;
  }

  /* Format ISO timestamp -> DD.MM.YYYY HH:mm (24-hour, NFR-12) */
  function formatDateTimeDMY(isoString) {
    if (!isoString) return "—";
    const dt = new Date(isoString);
    if (Number.isNaN(dt.getTime())) return String(isoString);
    return `${formatDateDMY(isoString)} ${pad2(dt.getHours())}:${pad2(dt.getMinutes())}`;
  }

  /* Format wall-clock time string "09:00:00" -> "09:00" (24-hour, NFR-12) */
  function formatTime24(timeStr) {
    if (!timeStr) return "";
    const parts = String(timeStr).split(":");
    if (parts.length >= 2) {
      return `${pad2(parts[0])}:${pad2(parts[1])}`;
    }
    return String(timeStr);
  }

  function formatWeekday(dayInt) {
    return WEEKDAYS[Number(dayInt)] || `Day ${dayInt}`;
  }

  function formatScheduleList(schedules) {
    if (!Array.isArray(schedules) || schedules.length === 0) {
      return "TBA";
    }
    return schedules
      .map(
        (s) =>
          `${formatWeekday(s.weekday)} ${formatTime24(s.start_time)}–${formatTime24(s.end_time)}`
      )
      .join(", ");
  }

  function formatAkts(credits) {
    if (credits === null || credits === undefined) return "—";
    return `${credits} AKTS`;
  }

  /* BR-19 / PA-4: null CGPA displays as en-dash, otherwise 2 decimal places */
  function formatCgpa(cgpa) {
    if (cgpa === null || cgpa === undefined || cgpa === "") {
      return "–";
    }
    return Number(cgpa).toFixed(2);
  }

  function formatEnrichedIssueMessage(err) {
    const baseMsg = err.message || "Validation failed.";
    if (err.rule_id === "BR-07" && err.course_code && err.prerequisite_code) {
      const actualLabel = err.actual_grade ? `actual: ${err.actual_grade}` : "not taken";
      const minLabel = err.minimum_grade || "DD";
      return `${err.course_code} requires ${err.prerequisite_code} (min ${minLabel}, ${actualLabel}). ${baseMsg}`;
    }
    if ((err.rule_id === "BR-09" || err.rule_id === "BR-10") && err.first && err.second) {
      const day = formatWeekday(err.first.weekday);
      const t1 = `${formatTime24(err.first.start_time)}–${formatTime24(err.first.end_time)}`;
      const t2 = `${formatTime24(err.second.start_time)}–${formatTime24(err.second.end_time)}`;
      return `${err.first.course_code} (${day} ${t1}) overlaps with ${err.second.course_code} (${day} ${t2}).`;
    }
    return baseMsg;
  }

  /* Render structured NFR-06 validation alert: Rule ID + Failure Reason + Corrective Action */
  function renderAlertHtml(err, variant = "danger") {
    const rule = err.rule_id ? `[${escapeHtml(err.rule_id)}]` : "[VALIDATION]";
    const msg = escapeHtml(formatEnrichedIssueMessage(err));
    const action = err.corrective_action
      ? `<span class="alert-action"><strong>Action:</strong> ${escapeHtml(err.corrective_action)}</span>`
      : "";
    return `
      <div class="alert alert-${escapeHtml(variant)}" role="alert">
        <span class="alert-rule">${rule}</span>
        <span>${msg}</span>
        ${action}
      </div>
    `;
  }

  function renderAlertsInto(container, errors, variant = "danger") {
    if (!container) return;
    if (!Array.isArray(errors) || errors.length === 0) {
      container.innerHTML = "";
      return;
    }
    container.innerHTML = errors.map((err) => renderAlertHtml(err, variant)).join("");
  }

  function showToast(message, variant = "success") {
    const host = document.getElementById("toast-container");
    if (!host) return;
    const node = document.createElement("div");
    node.className = `toast toast-${variant}`;
    node.textContent = message;
    host.appendChild(node);
    setTimeout(() => {
      node.remove();
    }, 4200);
  }

  function openModal(id) {
    const el = document.getElementById(id);
    if (el) el.classList.add("open");
  }

  function closeModal(id) {
    const el = document.getElementById(id);
    if (el) el.classList.remove("open");
  }

  function wireModalCloseButtons() {
    document.querySelectorAll(".close-modal-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.getAttribute("data-target");
        if (target) closeModal(target);
      });
    });
    document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
      backdrop.addEventListener("click", (ev) => {
        if (ev.target === backdrop) {
          backdrop.classList.remove("open");
        }
      });
    });
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape") {
        document.querySelectorAll(".modal-backdrop.open").forEach((el) => {
          el.classList.remove("open");
        });
      }
    });
  }

  function statusBadgeHtml(status) {
    const s = String(status || "").toUpperCase();
    if (s === "APPROVED") return `<span class="badge badge-success">APPROVED</span>`;
    if (s === "REJECTED") return `<span class="badge badge-danger">REJECTED</span>`;
    if (s === "PENDING") return `<span class="badge badge-warning">PENDING</span>`;
    if (s === "DRAFT") return `<span class="badge badge-primary">DRAFT</span>`;
    return `<span class="badge badge-neutral">${escapeHtml(s || "—")}</span>`;
  }

  return {
    escapeHtml,
    formatDateDMY,
    formatDateTimeDMY,
    formatTime24,
    formatWeekday,
    formatScheduleList,
    formatAkts,
    formatCgpa,
    formatEnrichedIssueMessage,
    renderAlertHtml,
    renderAlertsInto,
    showToast,
    openModal,
    closeModal,
    wireModalCloseButtons,
    statusBadgeHtml,
  };
})();
