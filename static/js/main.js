// main.js — students will add JavaScript here as features are built

document.querySelectorAll(".category-bar-fill[data-pct]").forEach((bar) => {
    bar.style.setProperty("--pct", `${bar.dataset.pct}%`);
});
