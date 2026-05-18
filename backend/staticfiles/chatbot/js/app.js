// THEME TOGGLE
function toggleTheme() {
  const html = document.documentElement;
  const current = html.getAttribute("data-theme");

  html.setAttribute(
    "data-theme",
    current === "dark" ? "light" : "dark"
  );
}

// PROFILE DROPDOWN
document.addEventListener("DOMContentLoaded", () => {
  const btn = document.getElementById("profileBtn");
  const menu = document.getElementById("profileMenu");

  if (btn && menu) {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      menu.style.display = menu.style.display === "block" ? "none" : "block";
    });

    document.addEventListener("click", () => {
      menu.style.display = "none";
    });
  }
});