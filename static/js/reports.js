(() => {
    const periodSelect = document.querySelector("#report-period");
    const customRange = document.querySelector("[data-custom-range-fields]");
    if (periodSelect && customRange) {
        const updateCustomRangeVisibility = () => {
            customRange.classList.toggle("is-hidden", periodSelect.value !== "custom");
        };
        periodSelect.addEventListener("change", updateCustomRangeVisibility);
        updateCustomRangeVisibility();
    }

    const dataElement = document.querySelector("#report-chart-data");
    const currencyElement = document.querySelector("#report-chart-currency");
    if (!dataElement || !currencyElement || typeof Chart === "undefined") {
        return;
    }

    const reportData = JSON.parse(dataElement.textContent);
    const currency = JSON.parse(currencyElement.textContent);
    const formatter = new Intl.NumberFormat(undefined, {
        style: "currency",
        currency,
        maximumFractionDigits: 2,
    });
    const styles = getComputedStyle(document.body);
    const themeColors = {
        accent: styles.getPropertyValue("--color-accent").trim(),
        text: styles.getPropertyValue("--color-text").trim(),
        muted: styles.getPropertyValue("--color-muted").trim(),
        border: styles.getPropertyValue("--color-border").trim(),
        surface: styles.getPropertyValue("--color-surface").trim(),
        income: styles.getPropertyValue("--color-income").trim(),
        expense: styles.getPropertyValue("--color-expense").trim(),
        warning: styles.getPropertyValue("--color-warning").trim(),
    };
    Chart.defaults.color = themeColors.text;
    Chart.defaults.borderColor = themeColors.border;
    Chart.defaults.font.family = '"Inter", "Segoe UI", Arial, sans-serif';
    const palette = [
        themeColors.income,
        themeColors.accent,
        themeColors.warning,
        themeColors.expense,
        "#7b7199",
        "#489698",
        "#9a7958",
        "#687480",
    ];
    const axisOptions = {
        border: { display: false, color: themeColors.border },
        grid: { color: themeColors.border },
        ticks: { color: themeColors.muted },
    };
    const tooltipOptions = {
        callbacks: {
            label(context) {
                const label = context.dataset.label
                    ? `${context.dataset.label}: `
                    : "";
                const value = context.chart.options.indexAxis === "y"
                    ? context.parsed.x
                    : context.parsed.y ?? context.parsed;
                return `${label}${formatter.format(value)}`;
            },
        },
    };
    const chartAnimation = window.matchMedia("(prefers-reduced-motion: reduce)").matches
        ? false
        : { duration: 500, easing: "easeOutQuart" };
    const createChart = (selector, config) => {
        const canvas = document.querySelector(`[data-report-chart="${selector}"]`);
        if (canvas) {
            new Chart(canvas, config);
        }
    };

    createChart("income-expenses", {
        type: "bar",
        data: {
            labels: reportData.income_expenses.labels,
            datasets: [
                {
                    label: "Income",
                    data: reportData.income_expenses.income,
                    backgroundColor: themeColors.income,
                    borderRadius: 3,
                },
                {
                    label: "Expenses",
                    data: reportData.income_expenses.expenses,
                    backgroundColor: themeColors.expense,
                    borderRadius: 3,
                },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            animation: chartAnimation,
            plugins: { legend: { position: "bottom" }, tooltip: tooltipOptions },
            scales: { x: axisOptions, y: { ...axisOptions, beginAtZero: true } },
        },
    });

    createChart("expense-breakdown", {
        type: "doughnut",
        data: {
            labels: reportData.expense_breakdown.labels,
            datasets: [
                {
                    data: reportData.expense_breakdown.values,
                    backgroundColor: palette,
                    borderColor: themeColors.surface,
                    borderWidth: 2,
                },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            animation: chartAnimation,
            cutout: "62%",
            plugins: {
                legend: { position: "bottom" },
                tooltip: {
                    callbacks: {
                        label(context) {
                            return `${context.label}: ${formatter.format(context.parsed)}`;
                        },
                    },
                },
            },
        },
    });

    createChart("monthly-trend", {
        type: "line",
        data: {
            labels: reportData.monthly_trend.labels,
            datasets: [
                {
                    label: "Expenses",
                    data: reportData.monthly_trend.expenses,
                    borderColor: themeColors.expense,
                    backgroundColor: `${themeColors.expense}1f`,
                    borderWidth: 2,
                    pointRadius: 2,
                    pointHoverRadius: 4,
                    tension: 0.2,
                    fill: true,
                },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            animation: chartAnimation,
            plugins: { legend: { display: false }, tooltip: tooltipOptions },
            scales: { x: axisOptions, y: { ...axisOptions, beginAtZero: true } },
        },
    });

    createChart("category-comparison", {
        type: "bar",
        data: {
            labels: reportData.category_comparison.labels,
            datasets: [
                {
                    label: "Expenses",
                    data: reportData.category_comparison.values,
                    backgroundColor: palette,
                    borderRadius: 3,
                },
            ],
        },
        options: {
            indexAxis: "y",
            responsive: true,
            maintainAspectRatio: false,
            animation: chartAnimation,
            plugins: { legend: { display: false }, tooltip: tooltipOptions },
            scales: { x: { ...axisOptions, beginAtZero: true }, y: axisOptions },
        },
    });
})();
