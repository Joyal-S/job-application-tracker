(function () {
  "use strict";

  // 1. Password visibility toggles
  document.querySelectorAll("[data-toggle-password]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var targetId = btn.getAttribute("data-toggle-password");
      var input = document.getElementById(targetId);
      if (!input) return;
      var show = input.type === "password";
      input.type = show ? "text" : "password";
      var icon = btn.querySelector("i");
      if (icon) {
        icon.className = show ? "bi bi-eye-slash" : "bi bi-eye";
      }
      btn.setAttribute(
        "aria-label",
        show ? "Hide password" : "Show password"
      );
    });
  });

  // 2. Loading indicator helper on form submit
  function setSubmitLoading(form) {
    var submitBtn = form.querySelector('button[type="submit"]');
    if (!submitBtn || submitBtn.disabled) return;
    submitBtn.disabled = true;
    var label = submitBtn.textContent.trim();
    submitBtn.innerHTML =
      '<span class="spinner-border spinner-border-sm me-2" aria-hidden="true"></span>' +
      (label || "Processing...");
  }

  // 3. Confirmation modal for destructive POST forms
  var modalEl = document.getElementById("confirmDeleteModal");
  var modalMessageEl = document.getElementById("confirmDeleteMessage");
  var modalConfirmBtn = document.getElementById("confirmDeleteSubmitBtn");
  var pendingForm = null;
  var bsModal =
    modalEl && window.bootstrap ? new window.bootstrap.Modal(modalEl) : null;

  document.querySelectorAll("form").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      var confirmMsg = form.getAttribute("data-confirm");
      if (confirmMsg && bsModal && form.dataset.confirmed !== "true") {
        event.preventDefault();
        pendingForm = form;
        if (modalMessageEl) {
          modalMessageEl.textContent = confirmMsg;
        }
        bsModal.show();
        return;
      }

      if ((form.method || "get").toLowerCase() === "post") {
        setSubmitLoading(form);
      }
    });
  });

  if (modalConfirmBtn) {
    modalConfirmBtn.addEventListener("click", function () {
      if (!pendingForm) return;
      pendingForm.dataset.confirmed = "true";
      modalConfirmBtn.disabled = true;
      modalConfirmBtn.innerHTML =
        '<span class="spinner-border spinner-border-sm me-2" aria-hidden="true"></span>Deleting...';
      pendingForm.submit();
    });
  }

  // 4. Analytics charts (Chart.js) when data element is present
  var dataScript = document.getElementById("analytics-chart-data");
  if (dataScript && window.Chart) {
    try {
      var chartData = JSON.parse(dataScript.textContent || "{}");
      var statusColors = {
        Applied: "#2563EB",
        "Under Review": "#D97706",
        Interview: "#7C3AED",
        Offer: "#16A34A",
        Rejected: "#DC2626",
        Withdrawn: "#64748B",
      };

      var statusCanvas = document.getElementById("statusDoughnutChart");
      if (
        statusCanvas &&
        Array.isArray(chartData.status_labels) &&
        chartData.status_labels.length > 0
      ) {
        new window.Chart(statusCanvas, {
          type: "doughnut",
          data: {
            labels: chartData.status_labels,
            datasets: [
              {
                data: chartData.status_counts,
                backgroundColor: chartData.status_labels.map(function (lbl) {
                  return statusColors[lbl] || "#64748B";
                }),
                borderColor: "#ffffff",
                borderWidth: 2,
              },
            ],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: "64%",
            plugins: {
              legend: {
                position: "bottom",
                labels: {
                  usePointStyle: true,
                  padding: 14,
                  font: { size: 12 },
                },
              },
            },
          },
        });
      }

      var monthlyCanvas = document.getElementById("monthlyBarChart");
      if (
        monthlyCanvas &&
        Array.isArray(chartData.monthly_labels) &&
        chartData.monthly_labels.length > 0
      ) {
        new window.Chart(monthlyCanvas, {
          type: "bar",
          data: {
            labels: chartData.monthly_labels,
            datasets: [
              {
                label: "Applications",
                data: chartData.monthly_counts,
                backgroundColor: "#2563EB",
                borderRadius: 6,
                maxBarThickness: 42,
              },
            ],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
              legend: { display: false },
            },
            scales: {
              y: {
                beginAtZero: true,
                ticks: { precision: 0 },
                grid: { color: "#e2e8f0" },
              },
              x: {
                grid: { display: false },
              },
            },
          },
        });
      }
    } catch (err) {
      // Fail gracefully if chart JSON is malformed
    }
  }
})();
